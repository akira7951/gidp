"""
MOPS 法人說明會一覽表爬蟲 Service

從公開資訊觀測站 (MOPS) 爬取法人說明會資料：
- 下載中文/英文 PDF 簡報 → 上傳 S3
- 解析影音連結 (YouTube / mp4) → 建立逐字稿任務

目標頁面: https://mopsov.twse.com.tw/mops/web/t100sb02_1
"""
import asyncio
import logging
import re
import time
import uuid as _uuid
from datetime import date,datetime
from typing import Optional

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import select,update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import S3_BUCKET
from app.core.database import AsyncSessionLocal
from app.models.transcripts import TranscriptList
from app.utils.job_tracker import AsyncJobTracker
from app.utils.s3_helper import S3Helper
from app.api.services import admin_transcript_service

logger = logging.getLogger(__name__)

# ----- 常數 -----

_MOPS_AJAX_URL = 'https://mopsov.twse.com.tw/mops/web/ajax_t100sb02_1'
_MOPS_PDF_URL = 'https://mopsov.twse.com.tw/server-java/FileDownLoad'

# 所有市場類型: 上市、上櫃、興櫃、公開發行
_MARKET_TYPES = ['sii','otc','rotc','pub']

_REQUEST_TIMEOUT = 30
_POLITE_DELAY = 1.0  # 請求間的禮貌性延遲（秒）

# S3 key prefix（與現有 transcript 共用）
S3_PREFIX = 'transcripts'

_COMMON_HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
    'Referer': 'https://mopsov.twse.com.tw/mops/web/t100sb02_1',
    'Accept': 'text/html, */*; q=0.01',
    'Accept-Language': 'zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7',
}

# 背景任務狀態追蹤
_crawl_status = {
    'is_running': False,
    'start_date': None,
    'end_date': None,
    'started_at': None,
    'last_result': None,
}


def get_crawl_status() -> dict:
    """取得目前爬蟲背景任務狀態"""
    return {**_crawl_status}


# ----- 日期工具 -----

def _roc_to_date(roc_str: str) -> Optional[date]:
    """
    民國年轉西元 date。
    例如: '115/04/14' → date(2026, 4, 14)
    """
    if not roc_str:
        return None
    try:
        parts = roc_str.strip().split('/')
        if len(parts) != 3:
            return None
        roc_year = int(parts[0])
        month = int(parts[1])
        day = int(parts[2])
        return date(roc_year + 1911, month, day)
    except (ValueError, TypeError):
        return None


def _date_to_roc(d: date) -> tuple:
    """西元 date → (民國年, 月份) tuple"""
    return d.year - 1911, d.month


# ----- 影音連結判斷 -----

def _classify_video_link(url: str) -> str:
    """
    分類影音連結類型。
    回傳: 'youtube', 'mp4_direct', 'webpro', 'skip'
    """
    if not url:
        return 'skip'
    lower = url.lower().strip()

    # YouTube
    if 'youtube.com' in lower or 'youtu.be' in lower:
        return 'youtube'

    # 直接 mp4 下載 (irconference.twse.com.tw)
    if lower.endswith('.mp4'):
        return 'mp4_direct'

    # TWSE WebPro（已有其他爬蟲處理）
    if 'webpro.twse.com.tw' in lower:
        return 'webpro'

    # 其他連結（公司自有等）
    return 'skip'


# ----- MOPS API 呼叫 -----

async def _fetch_mops_data(
    client: httpx.AsyncClient,
    year: int,
    month: int,
    market_type: str
) -> str:
    """
    呼叫 MOPS AJAX API 取得 HTML 回應。
    year: 民國年 (e.g. 115)
    month: 月份 (e.g. 4)
    market_type: 'sii', 'otc', 'rotc', 'pub'
    """
    payload = {
        'encodeURIComponent': 1,
        'step': 1,
        'firstin': 1,
        'off': 1,
        'TYPEK': market_type,
        'year': str(year),
        'month': str(month).zfill(2),
    }
    try:
        resp = await client.post(
            _MOPS_AJAX_URL,
            data=payload,
            headers=_COMMON_HEADERS,
            timeout=_REQUEST_TIMEOUT
        )
        resp.raise_for_status()
        return resp.text
    except Exception as e:
        logger.error(f'[MOPS] Fetch failed for {market_type} {year}/{month}: {e}')
        return ''


def _parse_table(html: str) -> list:
    """
    解析 MOPS 回傳的 HTML 表格，回傳結構化資料列表。
    每筆包含: stock_code, company_name, date, time, location,
              topic, pdf_zh, pdf_en, company_link, video_link
    """
    if not html:
        return []

    soup = BeautifulSoup(html, 'html.parser')
    table = soup.find('table')
    if not table:
        return []

    rows = table.find_all('tr')
    results = []

    # 跳過 header row (row 0) 和 sub-header row (row 1: 簡報 中/英)
    for row in rows[2:]:
        tds = row.find_all('td')
        if len(tds) < 7:
            continue

        stock_code = tds[0].get_text(strip=True)
        if not stock_code or not stock_code.isdigit():
            continue

        company_name = tds[1].get_text(strip=True) if len(tds) > 1 else ''
        roc_date = tds[2].get_text(strip=True) if len(tds) > 2 else ''
        conf_time = tds[3].get_text(strip=True) if len(tds) > 3 else ''
        location = tds[4].get_text(strip=True) if len(tds) > 4 else ''
        topic = tds[5].get_text(strip=True) if len(tds) > 5 else ''

        # PDF 檔名（從 <a> tag 的 onclick 中提取）
        pdf_zh = ''
        pdf_en = ''

        # 法人說明會簡報欄位（第 7, 8 欄是中文/英文簡報）
        # 表格結構: [代碼, 名稱, 日期, 時間, 地點, 主題, 簡報(中), 簡報(英), 公司連結, 影音, 境外, ...]
        if len(tds) > 6:
            for a in tds[6].find_all('a'):
                text = a.get_text(strip=True)
                if text.endswith('.pdf'):
                    pdf_zh = text
                    break
        if len(tds) > 7:
            for a in tds[7].find_all('a'):
                text = a.get_text(strip=True)
                if text.endswith('.pdf'):
                    pdf_en = text
                    break

        # 影音連結 (第 10 欄)
        video_link = ''
        if len(tds) > 9:
            for a in tds[9].find_all('a'):
                href = a.get('href', '')
                if href and href.startswith('http'):
                    video_link = href
                    break

        results.append({
            'stock_code': stock_code,
            'company_name': company_name,
            'roc_date': roc_date,
            'time': conf_time,
            'location': location,
            'topic': topic,
            'pdf_zh': pdf_zh,
            'pdf_en': pdf_en,
            'video_link': video_link,
        })

    return results


# ----- PDF 下載 -----

async def _download_pdf(client: httpx.AsyncClient, filename: str) -> Optional[bytes]:
    """
    從 MOPS 下載 PDF 檔案。
    使用隱藏表單 fm_fileDownload 的 POST 請求機制。
    """
    if not filename:
        return None
    try:
        payload = {
            'step': 9,
            'filePath': '/home/html/nas/STR/',
            'fileName': filename,
            'functionName': 't100sb02_1',
        }
        resp = await client.post(
            _MOPS_PDF_URL,
            data=payload,
            headers=_COMMON_HEADERS,
            timeout=_REQUEST_TIMEOUT
        )
        resp.raise_for_status()

        # 確認回傳的是 PDF 而非 HTML 錯誤頁面
        content_type = resp.headers.get('content-type', '')
        if 'application/pdf' in content_type or len(resp.content) > 1000:
            return resp.content
        else:
            logger.warning(f'[MOPS] PDF download got non-PDF response for {filename}')
            return None
    except Exception as e:
        logger.error(f'[MOPS] PDF download failed for {filename}: {e}')
        return None


# ----- 去重檢查 -----

async def _check_duplicate(
    db: AsyncSession,
    stock_code: str,
    call_date: date,
    source_identifier: str
) -> bool:
    """
    檢查 DB 是否已存在相同 stock_code + earnings_call_date + audio_url 且非失敗狀態。
    source_identifier 用作 audio_url 欄位儲存（作為 MOPS 來源識別）。
    """
    stmt = select(TranscriptList.id).where(
        TranscriptList.stock_code == stock_code,
        TranscriptList.earnings_call_date == call_date,
        TranscriptList.audio_url == source_identifier,
        TranscriptList.status != 'failed'
    ).limit(1)
    result = await db.execute(stmt)
    return result.first() is not None


# ----- 主流程 -----

async def sync_mops_briefings(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None
) -> dict:
    """
    主入口：爬取 MOPS 法人說明會資料。
    只處理有可解析影音連結（YouTube / mp4）的項目，
    PDF 簡報會附加在同一筆影音記錄的 S3 資料夾下。

    Args:
        start_date: 開始日期（含），預設為今天
        end_date: 結束日期（含），預設為今天

    Returns:
        統計結果 dict
    """
    start_time = time.perf_counter()
    today = date.today()
    sd = start_date or today
    ed = end_date or today

    stats = {
        'total_scanned': 0,
        'pdf_uploaded': 0,
        'video_tasks_created': 0,
        'skipped_duplicate': 0,
        'skipped_no_video': 0,
        'skipped_webpro': 0,
        'skipped_youtube': 0,
        'skipped_date_out_of_range': 0,
        'pdf_download_failed': 0,
        'errors': 0,
        'markets_fetched': 0,
    }

    logger.info(f'[MOPS] Starting crawl: {sd} ~ {ed}')

    # 計算需要抓取的年月組合
    months_to_fetch = set()
    current = sd
    while current <= ed:
        roc_year, month = _date_to_roc(current)
        months_to_fetch.add((roc_year, month))
        # 移到下個月
        if current.month == 12:
            current = current.replace(year=current.year + 1, month=1, day=1)
        else:
            current = current.replace(month=current.month + 1, day=1)

    async with httpx.AsyncClient() as client:
        for roc_year, month in sorted(months_to_fetch):
            for market_type in _MARKET_TYPES:
                logger.info(f'[MOPS] Fetching {market_type} {roc_year}/{month:02d}')

                html = await _fetch_mops_data(client, roc_year, month, market_type)
                if not html:
                    continue

                stats['markets_fetched'] += 1
                entries = _parse_table(html)
                logger.info(f'[MOPS] Parsed {len(entries)} entries for {market_type} {roc_year}/{month:02d}')

                for entry in entries:
                    stats['total_scanned'] += 1

                    # 日期轉換 & 過濾
                    call_date = _roc_to_date(entry['roc_date'])
                    if not call_date:
                        continue
                    if call_date < sd or call_date > ed:
                        stats['skipped_date_out_of_range'] += 1
                        continue

                    stock_code = entry['stock_code']

                    # --- 先判斷影音連結，只處理有可解析影音的項目 ---
                    video_link = entry['video_link']
                    video_type = _classify_video_link(video_link)

                    if video_type == 'skip':
                        stats['skipped_no_video'] += 1
                        continue

                    if video_type == 'webpro':
                        stats['skipped_webpro'] += 1
                        continue

                    if video_type == 'youtube':
                        stats['skipped_youtube'] += 1
                        continue

                    # YouTube 或直接 mp4 → 建立逐字稿任務
                    async with AsyncSessionLocal() as db:
                        try:
                            if await _check_duplicate(db, stock_code, call_date, video_link):
                                stats['skipped_duplicate'] += 1
                                logger.debug(f'[MOPS] Duplicate video: {stock_code} {call_date}')
                                continue

                            payload = {
                                'stock_code': stock_code,
                                'earnings_call_date': call_date.isoformat(),
                                'audio_url': video_link,
                                'source_type': 'crawler',
                                'is_published': 0
                            }
                            result = await admin_transcript_service.create_url_task(db=db, payload=payload)

                            if result.get('success'):
                                stats['video_tasks_created'] += 1
                                task_uuid = result['data']['uuid']
                                task_id = result['data']['id']
                                logger.info(
                                    f'[MOPS] Video task created: {stock_code} {call_date} '
                                    f'{video_type} → id={task_id}'
                                )

                                # PDF 附加到同一筆影音記錄的 S3 資料夾
                                await _upload_pdfs_for_record(
                                    client, entry, task_uuid, task_id,
                                    stock_code, call_date, db, stats
                                )
                            else:
                                stats['errors'] += 1
                                logger.error(f'[MOPS] create_url_task failed: {result}')
                        except Exception as e:
                            stats['errors'] += 1
                            logger.error(f'[MOPS] Error processing video {stock_code}: {e}')

                # 禮貌性延遲
                await asyncio.sleep(_POLITE_DELAY)

    elapsed = round(time.perf_counter() - start_time, 3)
    stats['elapsed_seconds'] = elapsed

    logger.info(f'[MOPS] Crawl completed in {elapsed}s: {stats}')
    return stats


async def _upload_pdfs_for_record(
    client: httpx.AsyncClient,
    entry: dict,
    file_uuid: str,
    transcript_id: int,
    stock_code: str,
    call_date: date,
    db: AsyncSession,
    stats: dict
):
    """
    下載 PDF 簡報並上傳至 S3，附加到已建立的影音記錄同一個 UUID 資料夾下。
    同時更新 DB 記錄的 pdf_zh_file_name / pdf_en_file_name 欄位。
    """
    pdf_zh = entry.get('pdf_zh', '')
    pdf_en = entry.get('pdf_en', '')

    if not pdf_zh and not pdf_en:
        return

    uploaded_files = []

    if pdf_zh:
        await asyncio.sleep(0.3)  # 禮貌性延遲
        pdf_zh_bytes = await _download_pdf(client, pdf_zh)
        if pdf_zh_bytes:
            key = f'{S3_PREFIX}/{file_uuid}/briefing_zh.pdf'
            try:
                await S3Helper.upload_bytes(
                    key=key,
                    data=pdf_zh_bytes,
                    content_type='application/pdf',
                    bucket=S3_BUCKET
                )
                uploaded_files.append(('zh', pdf_zh))
                stats['pdf_uploaded'] += 1
                logger.info(f'[MOPS] PDF uploaded: {key} ({len(pdf_zh_bytes)} bytes)')
            except Exception as e:
                stats['pdf_download_failed'] += 1
                logger.error(f'[MOPS] PDF upload failed for {pdf_zh}: {e}')
        else:
            stats['pdf_download_failed'] += 1

    if pdf_en:
        await asyncio.sleep(0.3)
        pdf_en_bytes = await _download_pdf(client, pdf_en)
        if pdf_en_bytes:
            key = f'{S3_PREFIX}/{file_uuid}/briefing_en.pdf'
            try:
                await S3Helper.upload_bytes(
                    key=key,
                    data=pdf_en_bytes,
                    content_type='application/pdf',
                    bucket=S3_BUCKET
                )
                uploaded_files.append(('en', pdf_en))
                stats['pdf_uploaded'] += 1
                logger.info(f'[MOPS] PDF uploaded: {key} ({len(pdf_en_bytes)} bytes)')
            except Exception as e:
                stats['pdf_download_failed'] += 1
                logger.error(f'[MOPS] PDF upload failed for {pdf_en}: {e}')
        else:
            stats['pdf_download_failed'] += 1

    # 更新 DB 記錄的 PDF 欄位
    if uploaded_files:
        from sqlalchemy import update
        update_vals = {}
        for lang,fname in uploaded_files:
            if lang == 'zh':
                update_vals['pdf_zh_file_name'] = fname
                update_vals['pdf_zh_file_type'] = 'pdf'
            elif lang == 'en':
                update_vals['pdf_en_file_name'] = fname
                update_vals['pdf_en_file_type'] = 'pdf'
        await db.execute(
            update(TranscriptList)
            .where(TranscriptList.id == transcript_id)
            .values(**update_vals)
        )
        await db.commit()
        logger.info(
            f'[MOPS] PDF attached to #{transcript_id}: '
            f'{[f[0] for f in uploaded_files]}'
        )


# ----- 背景 / 排程包裝 -----

async def run_mops_crawl_bg(start_date: date, end_date: date):
    """背景執行包裝：追蹤狀態 + 捕捉所有未預期錯誤"""
    _crawl_status['is_running'] = True
    _crawl_status['start_date'] = start_date.isoformat()
    _crawl_status['end_date'] = end_date.isoformat()
    _crawl_status['started_at'] = datetime.now().isoformat()
    _crawl_status['last_result'] = None
    try:
        result = await sync_mops_briefings(start_date, end_date)
        _crawl_status['last_result'] = result
        logger.info(f'[MOPS] Background crawl done: {result}')
    except Exception as e:
        _crawl_status['last_result'] = {'error': str(e)}
        logger.error(f'[MOPS] Background crawl failed: {e}', exc_info=True)
    finally:
        _crawl_status['is_running'] = False


async def scheduled_sync_today(db):
    """
    排程專用入口：每日平日 17:00 執行，爬取當天的 MOPS 法說會資料。
    db 參數由 scheduler DB wrapper 傳入，用於 JobTracker 存檔日誌。
    失敗的任務自動取消釋出 (is_published=0)。
    """
    async with AsyncJobTracker('sync_mops_briefings_daily', session=db) as tracker:
        today = date.today()
        logger.info(f'[MOPS] Scheduled daily sync triggered for {today}')
        result = await sync_mops_briefings(start_date=today, end_date=today)
        logger.info(f'[MOPS] Scheduled daily sync result: {result}')

        # 將所有失敗的任務設為未釋出
        async with AsyncSessionLocal() as cleanup_db:
            stmt = (
                update(TranscriptList)
                .where(
                    TranscriptList.status == 'failed',
                    TranscriptList.is_published == 1
                )
                .values(is_published=0)
            )
            res = await cleanup_db.execute(stmt)
            await cleanup_db.commit()
            if res.rowcount:
                logger.info(f'[MOPS] Auto-unpublished {res.rowcount} failed record(s)')

        return result
