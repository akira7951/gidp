"""
TWSE WebPro 影片爬蟲 Service

從 TWSE WebPro 影音傳播網 (站外法說會影片) 公開 REST API 爬取影片連結
篩選 YouTube 連結後自動建立逐字稿任務。

目標頁面: https://webpro.twse.com.tw/WebPortal/vod/101/?categoryId=170&viewType=list
"""
import asyncio
import logging
import time
from datetime import datetime,date
import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.models.transcripts import TranscriptList
from app.utils.job_tracker import AsyncJobTracker
from app.api.services import admin_transcript_service

logger = logging.getLogger(__name__)

# TWSE WebPro 公開 API
_TWSE_API_URL = (
    'https://webpro.twse.com.tw/WebPortal/service/v2/videoHome/'
    'categoryMaterialList/'
)
_PAGE_SIZE = 50
_REQUEST_TIMEOUT = 30
_CATEGORY_ID_EXTERNAL = 170  # 站外連結

# 背景任務狀態追蹤
_crawl_status = {
    'is_running': False,
    'start_date': None,
    'end_date': None,
    'started_at': None,
    'last_result': None,
}

def get_crawl_status()->dict:
    """取得目前爬蟲背景任務狀態"""
    return {**_crawl_status}

def _is_youtube_url(url: str)->bool:
    """判斷是否為 YouTube 連結"""
    if not url:
        return False
    lower = url.lower()
    return 'youtube.com' in lower or 'youtu.be' in lower

def _parse_event_date(event_date_str: str)->date | None:
    """解析 API 回傳的 eventDate: '2026-04-13 00:00:00.0' → date"""
    if not event_date_str:
        return None
    try:
        return datetime.strptime(event_date_str[:10],'%Y-%m-%d').date()
    except (ValueError, TypeError):
        return None

async def _fetch_page(client: httpx.AsyncClient,page: int)->dict | None:
    """呼叫 TWSE API 取得指定頁的資料（分頁參數為 pageNumber）"""
    try:
        resp = await client.get(_TWSE_API_URL,params={
            'pagingSize': _PAGE_SIZE,
            'order': 'eventDate',
            'pageNumber': page,
            'categoryId': _CATEGORY_ID_EXTERNAL,
        },timeout=_REQUEST_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        logger.error(f'[TWSEWebPro] API page {page} fetch failed: {e}')
        return None

async def _check_duplicate(db: AsyncSession,stock_code: str,call_date: date,audio_url: str)->bool:
    """
    檢查 DB 是否已存在相同 stock_code + earnings_call_date + audio_url 且非失敗狀態。
    failed 狀態的記錄不算重複，允許重新建立任務（例如直播尚未開始導致的失敗）。
    """
    stmt = select(TranscriptList.id).where(
        TranscriptList.stock_code==stock_code,
        TranscriptList.earnings_call_date==call_date,
        TranscriptList.audio_url==audio_url,
        TranscriptList.status != 'failed'
    ).limit(1)
    result = await db.execute(stmt)
    return result.first() is not None

async def sync_twse_webpro_videos(start_date: date,end_date: date)->dict:
    """
    主入口：爬取 TWSE WebPro 站外法說會影片，篩選 YouTube 連結後建立逐字稿任務。

    資料按 eventDate 降序排列，一旦該頁最小日期早於 start_date 即停止翻頁。

    Args:
        start_date: 開始日期（含）
        end_date: 結束日期（含）

    Returns:
        統計結果 dict
    """
    start_time = time.perf_counter()
    stats = {
        'total_scanned': 0,
        'videos_found': 0,
        'tasks_created': 0,
        'skipped_not_category_170': 0,
        'skipped_no_stock_code': 0,
        'skipped_duplicate': 0,
        'skipped_youtube': 0,
        'skipped_date_out_of_range': 0,
        'errors': 0,
        'pages_fetched': 0,
    }

    logger.info(f'[TWSEWebPro] Starting crawl: {start_date} ~ {end_date}')

    async with httpx.AsyncClient() as client:
        current_page = 1
        while True:
            data = await _fetch_page(client,current_page)
            if not data:
                logger.warning(f'[TWSEWebPro] No data from page {current_page}, stopping')
                break

            stats['pages_fetched']+=1

            # 取得 materials
            materials = (
                data.get('result',{})
                .get('materials',{})
                .get('material',[])
            )

            if not materials:
                logger.info(f'[TWSEWebPro] No materials on page {current_page}, stopping')
                break

            # 追蹤該頁最小日期 用於提前停止
            page_min_date = None

            for item in materials:
                stats['total_scanned']+=1

                # 解析日期
                event_date = _parse_event_date(item.get('eventDate'))
                if not event_date:
                    continue

                # 追蹤最小日期
                if page_min_date is None or event_date < page_min_date:
                    page_min_date = event_date

                # 日期過濾
                if event_date < start_date or event_date > end_date:
                    stats['skipped_date_out_of_range']+=1
                    continue

                # 只處理 categoryId=170（站外連結），API 會混入其他分類
                if item.get('categoryId') != _CATEGORY_ID_EXTERNAL:
                    stats['skipped_not_category_170']+=1
                    continue

                # 跳過 YouTube 連結（使用者要求跳過 YT 部分，可能因為被擋）
                web_link = item.get('webLinkPath','') or ''
                if _is_youtube_url(web_link):
                    stats['skipped_youtube'] += 1
                    continue

                stats['videos_found']+=1

                # stock_code 直接從 agentUserName 欄位取得股票代碼
                stock_code = (item.get('agentUserName') or '').strip()
                if not stock_code:
                    stats['skipped_no_stock_code']+=1
                    logger.debug(f'[TWSEWebPro] No stock_code for: {item.get("name")}')
                    continue

                # 使用獨立 DB session 建立任務
                async with AsyncSessionLocal() as db:
                    try:
                        # 檢查重複
                        if await _check_duplicate(db,stock_code,event_date,web_link):
                            stats['skipped_duplicate']+=1
                            logger.debug(f'[TWSEWebPro] Duplicate: {stock_code} {event_date} {web_link}')
                            continue

                        # 建立逐字稿任務（會在背景執行 yt-dlp + Gemini）
                        payload = {
                            'stock_code': stock_code,
                            'earnings_call_date': event_date.isoformat(),
                            'audio_url': web_link,
                            'source_type': 'crawler',
                            'is_published': 1
                        }
                        result = await admin_transcript_service.create_url_task(db=db,payload=payload)

                        if result.get('success'):
                            stats['tasks_created']+=1
                            logger.info(
                                f'[TWSEWebPro] Task created: {stock_code} '
                                f'{event_date} {web_link} → id={result["data"]["id"]}'
                            )
                        else:
                            stats['errors']+=1
                            logger.error(f'[TWSEWebPro] create_url_task failed: {result}')

                    except Exception as e:
                        stats['errors']+=1
                        logger.error(f'[TWSEWebPro] Error processing {stock_code}: {e}')

            # —— 日期提前停止(非常重要)——
            # 資料按 eventDate 降序排列，該頁最小日期已早於 start_date → 停止翻頁
            if page_min_date and page_min_date < start_date:
                logger.info(
                    f'[TWSEWebPro] Page {current_page} min date {page_min_date} < {start_date}, stopping'
                )
                break

            current_page+=1

            # 禮貌性延遲
            await asyncio.sleep(0.5)

    elapsed = round(time.perf_counter()-start_time,3)
    stats['elapsed_seconds'] = elapsed

    logger.info(f'[TWSEWebPro] Crawl completed in {elapsed}s: {stats}')
    return stats

async def run_twse_webpro_crawl_bg(start_date: date,end_date: date):
    """背景執行包裝：追蹤狀態 + 捕捉所有未預期錯誤"""
    _crawl_status['is_running'] = True
    _crawl_status['start_date'] = start_date.isoformat()
    _crawl_status['end_date'] = end_date.isoformat()
    _crawl_status['started_at'] = datetime.now().isoformat()
    _crawl_status['last_result'] = None
    try:
        result = await sync_twse_webpro_videos(start_date,end_date)
        _crawl_status['last_result'] = result
        logger.info(f'[TWSEWebPro] Background crawl done: {result}')
    except Exception as e:
        _crawl_status['last_result'] = {'error': str(e)}
        logger.error(f'[TWSEWebPro] Background crawl failed: {e}',exc_info=True)
    finally:
        _crawl_status['is_running'] = False

async def scheduled_sync_today(db):
    """
    排程專用入口：每日定時執行，爬取當天的 TWSE WebPro 影片。
    db 參數由 scheduler DB wrapper 傳入，用於 JobTracker 存檔日誌。
    """
    async with AsyncJobTracker('sync_twse_webpro_daily',session=db) as tracker:
        today = date.today()
        logger.info(f'[TWSEWebPro] Scheduled daily sync triggered for {today}')
        result = await sync_twse_webpro_videos(start_date=today,end_date=today)
        logger.info(f'[TWSEWebPro] Scheduled daily sync result: {result}')
        return result
