import asyncio
import logging
import time
import os
import tempfile
import subprocess
import uuid as _uuid

from fastapi import Request
from fastapi.templating import Jinja2Templates
from sqlalchemy import select,func,update,delete
from sqlalchemy.ext.asyncio import AsyncSession
import google.generativeai as genai

from app.core.config import S3_BUCKET,YT_PROXY
from app.core.database import AsyncSessionLocal
from app.adapters.gemini_adapter import gemini_adapter
from app.models.transcripts import TranscriptList,TranscriptPrompt
from app.utils.time import TimeService
from app.utils.s3_helper import S3Helper
from app.api.ws_manager import transcript_ws_manager

logger = logging.getLogger(__name__)
templates = Jinja2Templates(directory='app/views')

# S3 key prefix
S3_PREFIX = 'transcripts'
# Transcript processing model name
_TRANSCRIPT_MODEL_NAME = 'gemini-3-pro-preview'

# 限制同時執行的背景轉譯任務數量（避免 CPU/記憶體爆掉）
_TRANSCRIPT_SEMAPHORE = asyncio.Semaphore(1)
# 背景任務超時時間（秒），超過即標記為失敗
_TASK_TIMEOUT = 7200  # 120 分鐘 (2小時)

async def _run_with_timeout(coro,transcript_id: int):
    """包裝背景任務，超時或未預期錯誤自動標記為 failed"""
    try:
        await asyncio.wait_for(coro,timeout=_TASK_TIMEOUT)
    except asyncio.TimeoutError:
        logger.error(f'[Transcript #{transcript_id}] Timed out after {_TASK_TIMEOUT}s')
        async with AsyncSessionLocal() as db:
            await db.execute(
                update(TranscriptList)
                .where(TranscriptList.id==transcript_id)
                .values(
                    status='failed',
                    error_message=f'處理逾時（超過 {_TASK_TIMEOUT // 60} 分鐘），自動標記為失敗',
                    processing_completed_at=TimeService.taipei_now()
                )
            )
            await db.commit()
            await _broadcast_update(transcript_id,db)
    except Exception as e:
        logger.error(f'[Transcript #{transcript_id}] Unexpected wrapper error: {e}')
        try:
            async with AsyncSessionLocal() as db:
                await db.execute(
                    update(TranscriptList)
                    .where(TranscriptList.id==transcript_id)
                    .values(
                        status='failed',
                        error_message=str(e)[:2000],
                        processing_completed_at=TimeService.taipei_now()
                    )
                )
                await db.commit()
                await _broadcast_update(transcript_id,db)
        except Exception:
            logger.error(f'[Transcript #{transcript_id}] Failed to update status after error')

async def _broadcast_update(transcript_id: int,db: AsyncSession):
    """從 DB 查詢該筆完整資料，透過 WebSocket 廣播到前端"""
    try:
        stmt = select(
            TranscriptList.id,
            TranscriptList.stock_code,
            TranscriptList.earnings_call_date,
            TranscriptList.source_type,
            TranscriptList.audio_file_name,
            TranscriptList.audio_file_type,
            TranscriptList.audio_url,
            TranscriptList.status,
            TranscriptList.is_published,
            TranscriptList.is_video_published,
            TranscriptList.created_at,
            TranscriptList.updated_at
        ).where(TranscriptList.id==transcript_id)
        result = await db.execute(stmt)
        row = result.first()
        if not row:
            return
        data = {
            'type': 'transcript_update',
            'data': {
                'id': row.id,
                'stock_code': row.stock_code or '-',
                'earnings_call_date': row.earnings_call_date.strftime('%Y-%m-%d') if row.earnings_call_date else '-',
                'source_type': row.source_type or '',
                'audio_file_name': row.audio_file_name or '-',
                'audio_file_type': row.audio_file_type or '',
                'audio_url': row.audio_url or '',
                'status': row.status or 'pending',
                'is_published': bool(row.is_published),
                'is_video_published': bool(row.is_video_published),
                'created_at': row.created_at.strftime('%Y/%m/%d %H:%M:%S') if row.created_at else '-',
                'updated_at': row.updated_at.strftime('%Y/%m/%d %H:%M:%S') if row.updated_at else '-',
            }
        }
        await transcript_ws_manager.broadcast(data)
    except Exception as e:
        logger.warning(f'[WS] broadcast failed for #{transcript_id}: {e}')

# 影音副檔名 → MIME type
_MIME_MAP = {
    'mp3': 'audio/mpeg','mp4': 'video/mp4','wav': 'audio/wav',
    'wma': 'audio/x-ms-wma','aac': 'audio/aac','m4a': 'audio/mp4',
    'ogg': 'audio/ogg','flac': 'audio/flac','webm': 'video/webm',
    'mpeg': 'video/mpeg','mpga': 'audio/mpeg',
    'mkv': 'video/x-matroska','mov': 'video/quicktime',
}

# Fallback prompts
_FALLBACK_STEP_A = (
    '請將此音檔轉成逐字稿。使用繁體中文輸出，加入適當標點符號。'
    '不能漏掉任何內容段落，數字請仔細判斷。'
    '良好段落格式，每段不超過200字。只輸出逐字稿。'
)
_FALLBACK_STEP_B = (
    '以下提供同一段音訊的兩份逐字稿，請比對合併產出最終版本。'
    '修正錯字、漏字，確保數字正確，格式統一。只輸出最終逐字稿。'
)

async def transcript_index(request: Request,db: AsyncSession)->Jinja2Templates:
    stmt = (
        select(
            TranscriptList.id,
            TranscriptList.stock_code,
            TranscriptList.earnings_call_date,
            TranscriptList.source_type,
            TranscriptList.audio_file_name,
            TranscriptList.audio_file_type,
            TranscriptList.audio_url,
            TranscriptList.status,
            TranscriptList.is_published,
            TranscriptList.is_video_published,
            TranscriptList.created_by,
            TranscriptList.updated_by,
            TranscriptList.created_at,
            TranscriptList.updated_at
        )
        .order_by(TranscriptList.id.desc())
    )
    result = await db.execute(stmt)
    transcript_list = [
        {
            **row._asdict(),
            'created_at': row.created_at.strftime('%Y/%m/%d %H:%M:%S') if row.created_at else None,
            'updated_at': row.updated_at.strftime('%Y/%m/%d %H:%M:%S') if row.updated_at else None,
        }
        for row in result.all()
    ]

    # 統計各狀態數量
    stats_stmt = (
        select(
            func.count().label('total'),
            func.sum(func.IF(TranscriptList.status=='completed',1,0)).label('completed'),
            func.sum(func.IF(TranscriptList.status=='processing',1,0)).label('processing'),
            func.sum(func.IF(TranscriptList.status=='failed',1,0)).label('failed')
        )
    )
    stats_result = await db.execute(stats_stmt)
    stats = stats_result.first()

    # 查詢 Prompt
    prompt_stmt = select(TranscriptPrompt).order_by(TranscriptPrompt.step.asc())
    prompt_result = await db.execute(prompt_stmt)
    prompts = prompt_result.scalars().all()

    # 整理 prompt 資料
    prompt_data = {}
    for p in prompts:
        key = 'stepA' if p.step == 1 else 'stepB'
        prompt_data[key] = {
            'content': p.prompt or '',
            'updated_at': TimeService.to_taipei(p.updated_at).strftime('%Y/%m/%d %H:%M:%S') if p.updated_at else None
        }

    return templates.TemplateResponse(
        'transcript.html',
        {
            'request': request,
            'header_title': '逐字稿管理 (Beta)',
            'transcript_list': transcript_list,
            'stats': {
                'total': stats.total or 0,
                'completed': int(stats.completed or 0),
                'processing': int(stats.processing or 0),
                'failed': int(stats.failed or 0)
            },
            'prompt_data': prompt_data
        }
    )

async def save_prompts(payload: dict,db: AsyncSession)->dict:
    """儲存 Prompt 僅更新有變更的欄位"""
    step_map = {'stepA': 1,'stepB': 2}
    result = {}

    for key,step_num in step_map.items():
        if key not in payload:
            continue
        content = payload[key]
        stmt = select(TranscriptPrompt).where(TranscriptPrompt.step==step_num)
        row = (await db.execute(stmt)).scalar_one_or_none()

        if row:
            row.prompt = content
        else:
            row = TranscriptPrompt(step=step_num,prompt=content)
            db.add(row)

        now_taipei = TimeService.taipei_now()
        row.updated_at = now_taipei
        await db.flush()

        result[key] = {
            'updated_at': now_taipei.strftime('%Y/%m/%d %H:%M:%S')
        }

    await db.commit()
    return result

#  Shared PDF attachment upload helper
async def _upload_pdf_attachment(file_uuid: str,pdf_bytes: bytes,pdf_filename: str,lang: str = 'zh')->tuple:
    """上傳 PDF/PPTX 附件到 S3，回傳 (pdf_file_name, pdf_file_type) 單組
    lang: 'zh' 或 'en'，決定 S3 檔名為 briefing_zh.pdf 或 briefing_en.pdf
    """
    ext = os.path.splitext(pdf_filename)[1].lower()  # .pdf / .pptx
    content_type_map = {
        '.pdf': 'application/pdf',
        '.pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    }
    file_type = ext.lstrip('.')  # pdf / pptx
    s3_filename = f'briefing_{lang}{ext}'
    content_type = content_type_map.get(ext,'application/octet-stream')
    from urllib.parse import quote
    encoded_name = quote(pdf_filename,safe='')
    disposition = f"attachment; filename=\"{encoded_name}\"; filename*=UTF-8''{encoded_name}"
    file_key = f'{S3_PREFIX}/{file_uuid}/{s3_filename}'
    await S3Helper.upload_bytes(key=file_key,data=pdf_bytes,content_type=content_type,content_disposition=disposition,bucket=S3_BUCKET)
    logger.info(f'[Transcript] PDF ({lang}) uploaded to S3: {file_key} (original: {pdf_filename})')
    return pdf_filename,file_type

async def _upload_pdf_pair(file_uuid: str,pdf_zh_bytes: bytes = None,pdf_zh_name: str = None,pdf_en_bytes: bytes = None,pdf_en_name: str = None)->tuple:
    """上傳中文/英文 PDF 附件，回傳 (zh_name, zh_type, en_name, en_type) 供 DB 記錄"""
    _zh_name,_zh_type = None,None
    _en_name,_en_type = None,None
    if pdf_zh_bytes and pdf_zh_name:
        try:
            _zh_name,_zh_type = await _upload_pdf_attachment(file_uuid,pdf_zh_bytes,pdf_zh_name,lang='zh')
        except Exception as e:
            logger.warning(f'PDF (zh) attachment upload failed: {e}')
    if pdf_en_bytes and pdf_en_name:
        try:
            _en_name,_en_type = await _upload_pdf_attachment(file_uuid,pdf_en_bytes,pdf_en_name,lang='en')
        except Exception as e:
            logger.warning(f'PDF (en) attachment upload failed: {e}')
    return _zh_name,_zh_type,_en_name,_en_type

#  Upload Processing Pipeline
async def process_upload(
    db: AsyncSession,
    file_bytes: bytes,
    filename: str,
    stock_code: str,
    earnings_call_date: str,
    is_exclusive: bool = False,
    created_by: str = 'System',
    pdf_zh_bytes: bytes = None,pdf_zh_name: str = None,
    pdf_en_bytes: bytes = None,pdf_en_name: str = None
)->dict:
    """建立 DB 記錄後，背景執行 Gemini 轉譯管線（不阻塞 HTTP 請求）"""
    file_uuid = str(_uuid.uuid4())
    ext = os.path.splitext(filename)[1].lstrip('.').lower() if filename else 'mp3'
    source_type = 'exclusive' if is_exclusive else 'upload'

    # 上傳 PDF 附件（中文/英文）
    _zh_name,_zh_type,_en_name,_en_type = await _upload_pdf_pair(file_uuid,pdf_zh_bytes,pdf_zh_name,pdf_en_bytes,pdf_en_name)

    record = TranscriptList(
        uuid=file_uuid,
        stock_code=stock_code,
        earnings_call_date=earnings_call_date,
        source_type=source_type,
        audio_file_name=filename,
        audio_file_type=ext,
        file_size=len(file_bytes),
        pdf_zh_file_name=_zh_name,
        pdf_zh_file_type=_zh_type,
        pdf_en_file_name=_en_name,
        pdf_en_file_type=_en_type,
        status='pending',
        created_by=created_by
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    transcript_id = record.id
    logger.info(f'[Transcript #{transcript_id}] Created (pending), uuid={file_uuid}')
    await _broadcast_update(transcript_id,db)

    # 背景執行（使用獨立 DB session，含超時保護）
    asyncio.create_task(_run_with_timeout(
        _process_upload_bg(transcript_id,file_uuid,file_bytes,filename,ext),
        transcript_id
    ))

    return {
        'success': True,
        'detail': '任務已建立，背景處理中',
        'data': {'id': transcript_id,'uuid': file_uuid}
    }

async def _process_upload_bg(transcript_id: int,file_uuid: str,file_bytes: bytes,filename: str,ext: str):
    """背景處理：S3 上傳 + Gemini 轉譯（獨立 DB session）"""
    async with _TRANSCRIPT_SEMAPHORE:
        logger.info(f'[Transcript #{transcript_id}] Acquired semaphore, starting processing')
        start_time = time.perf_counter()
        async with AsyncSessionLocal() as db:
            try:
                await db.execute(
                    update(TranscriptList)
                    .where(TranscriptList.id==transcript_id)
                    .values(status='processing',processing_started_at=TimeService.taipei_now())
                )
                await db.commit()
                await _broadcast_update(transcript_id,db)

                # 上傳原始音檔到 S3
                source_key = f'{S3_PREFIX}/{file_uuid}/source.{ext}'
                mime = _MIME_MAP.get(ext,'application/octet-stream')
                await S3Helper.upload_bytes(key=source_key,data=file_bytes,content_type=mime,bucket=S3_BUCKET)
                logger.info(f'[Transcript #{transcript_id}] Source uploaded to S3')

                # 轉 mp3 後送 Gemini 原始檔可能是 webm/mkv/mp4 等影片格式
                if ext == 'mp3':
                    gemini_bytes,gemini_name = file_bytes,filename
                else:
                    gemini_bytes = await _convert_to_mp3(file_bytes,ext)
                    gemini_name = os.path.splitext(filename)[0] + '.mp3'
                    logger.info(f'[Transcript #{transcript_id}] Converted to mp3 for Gemini ({len(gemini_bytes)} bytes)')

                # Gemini 三步驟轉譯管線
                final_text = await _run_transcript_pipeline(gemini_bytes,gemini_name,db)
                logger.info(f'[Transcript #{transcript_id}] Gemini pipeline done')

                # 上傳 transcript.json
                transcript_data = {'uuid': file_uuid,'model': _TRANSCRIPT_MODEL_NAME,'text': final_text}
                transcript_key = f'{S3_PREFIX}/{file_uuid}/transcript.json'
                await S3Helper.upload_json(key=transcript_key,data=transcript_data,bucket=S3_BUCKET)

                # 取得音檔時長
                duration = await _get_duration(file_bytes,ext)

                # 更新 DB 為 completed
                await db.execute(
                    update(TranscriptList)
                    .where(TranscriptList.id==transcript_id)
                    .values(
                        status='completed',
                        duration=duration,
                        is_video_published=1,
                        processing_completed_at=TimeService.taipei_now()
                    )
                )
                await db.commit()
                await _broadcast_update(transcript_id,db)

                elapsed = round(time.perf_counter()-start_time,3)
                logger.info(f'[Transcript #{transcript_id}] Completed in {elapsed}s')

            except Exception as e:
                error_msg = str(e)
                logger.error(f'[Transcript #{transcript_id}] Failed: {error_msg}')
                await db.execute(
                    update(TranscriptList)
                    .where(TranscriptList.id==transcript_id)
                    .values(
                        status='failed',
                        error_message=error_msg[:2000],
                        processing_completed_at=TimeService.taipei_now()
                    )
                )
                await db.commit()
                await _broadcast_update(transcript_id,db)

# Gemini Pipeline Helpers
async def _get_prompts(db: AsyncSession)->tuple:
    """
    從 DB 取得 StepA / StepB prompt，若無則使用 fallback
    回傳 (step_a_prompt, step_b_prompt)
    """
    stmt = select(TranscriptPrompt).order_by(TranscriptPrompt.step.asc())
    rows = (await db.execute(stmt)).scalars().all()
    prompt_map = {r.step: r.prompt for r in rows if r.prompt}

    step_a = prompt_map.get(1) or _FALLBACK_STEP_A
    step_b = prompt_map.get(2) or _FALLBACK_STEP_B

    if 1 not in prompt_map:
        logger.warning('StepA prompt not found in DB, using fallback')
    if 2 not in prompt_map:
        logger.warning('StepB prompt not found in DB, using fallback')

    return step_a,step_b

async def _gemini_transcribe(file_bytes: bytes,filename: str,prompt: str)->str:
    """
    上傳音檔到 Gemini File API → generate_content 取得逐字稿文字
    """
    mime = _MIME_MAP.get(
        os.path.splitext(filename)[1].lstrip('.').lower(),
        'audio/mpeg'
    )

    # 寫入暫存檔後上傳 (genai.upload_file 需要檔案路徑)
    with tempfile.NamedTemporaryFile(suffix=os.path.splitext(filename)[1],delete=False) as tmp:
        tmp.write(file_bytes)
        tmp_path = tmp.name

    try:
        # 上傳到 Gemini File API
        uploaded = await asyncio.to_thread(
            genai.upload_file,tmp_path,
            mime_type=mime,display_name=filename
        )
        logger.info(f'Gemini file uploaded: {uploaded.name}')

        # 等待檔案處理完成
        while uploaded.state.name == 'PROCESSING':
            await asyncio.sleep(2)
            uploaded = await asyncio.to_thread(genai.get_file,uploaded.name)

        if uploaded.state.name == 'FAILED':
            raise RuntimeError(f'Gemini file processing failed: {uploaded.name}')

        # generate_content
        model = gemini_adapter.get_model('gemini-3')
        response = await asyncio.to_thread(
            model.generate_content,[prompt,uploaded]
        )

        # 清理遠端檔案
        try:
            await asyncio.to_thread(genai.delete_file,uploaded.name)
        except Exception:
            pass

        return response.text or ''
    finally:
        os.unlink(tmp_path)

async def _run_transcript_pipeline(file_bytes: bytes,filename: str,db: AsyncSession)->str:
    """
    Gemini 三步驟轉譯管線：
    1. StepA prompt × 2 (平行非同步)
    2. StepB prompt 合併兩份結果
    """
    step_a_prompt,step_b_prompt = await _get_prompts(db)

    # StepA × 2 平行執行
    logger.info('Pipeline: running StepA x2 in parallel...')
    task_a1 = asyncio.create_task(_gemini_transcribe(file_bytes,filename,step_a_prompt))
    task_a2 = asyncio.create_task(_gemini_transcribe(file_bytes,filename,step_a_prompt))
    result_a1,result_a2 = await asyncio.gather(task_a1,task_a2)
    logger.info(f'Pipeline: StepA done, A1={len(result_a1)} chars, A2={len(result_a2)} chars')

    # StepB 合併
    logger.info('Pipeline: running StepB merge...')
    step_b_input = (
        f'{step_b_prompt}\n\n'
        f'=== 逐字稿 A ===\n{result_a1}\n\n'
        f'=== 逐字稿 B ===\n{result_a2}'
    )
    model = gemini_adapter.get_model(_TRANSCRIPT_MODEL_NAME)
    response = await asyncio.to_thread(
        model.generate_content,step_b_input
    )
    final_text = response.text or ''
    logger.info(f'Pipeline: StepB done, final={len(final_text)} chars')

    return final_text

#  URL Task / Delete / Retry
async def create_url_task(db: AsyncSession,payload: dict,pdf_zh_bytes: bytes = None,pdf_zh_name: str = None,pdf_en_bytes: bytes = None,pdf_en_name: str = None)->dict:
    """建立 DB 記錄後，背景執行 YouTube 下載 + Gemini 轉譯"""
    file_uuid = str(_uuid.uuid4())
    source_type = payload.get('source_type') or ('exclusive' if payload.get('is_exclusive') else 'url')
    audio_url = payload.get('audio_url','').strip()

    # 上傳 PDF 附件（中文/英文）
    _zh_name,_zh_type,_en_name,_en_type = await _upload_pdf_pair(file_uuid,pdf_zh_bytes,pdf_zh_name,pdf_en_bytes,pdf_en_name)

    record = TranscriptList(
        uuid=file_uuid,
        stock_code=payload.get('stock_code',None),
        earnings_call_date=payload.get('earnings_call_date'),
        source_type=source_type,
        audio_url=audio_url,
        is_published=payload.get('is_published',0),
        pdf_zh_file_name=_zh_name,
        pdf_zh_file_type=_zh_type,
        pdf_en_file_name=_en_name,
        pdf_en_file_type=_en_type,
        status='pending',
        created_by=payload.get('created_by','System')
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)
    transcript_id = record.id
    logger.info(f'[Transcript #{transcript_id}] URL task created, uuid={file_uuid}')
    await _broadcast_update(transcript_id,db)

    # 背景執行（含超時保護）
    asyncio.create_task(_run_with_timeout(
        _process_url_bg(transcript_id,file_uuid,audio_url),
        transcript_id
    ))

    return {
        'success': True,
        'detail': '任務已建立，背景處理中',
        'data': {'id': transcript_id,'uuid': file_uuid}
    }

async def _process_url_bg(transcript_id: int,file_uuid: str,audio_url: str):
    """背景處理：YouTube 下載 + S3 上傳 + Gemini 轉譯（獨立 DB session）"""
    async with _TRANSCRIPT_SEMAPHORE:
        logger.info(f'[Transcript #{transcript_id}] Acquired semaphore, starting URL processing')
        start_time = time.perf_counter()
        async with AsyncSessionLocal() as db:
            try:
                await db.execute(
                    update(TranscriptList)
                    .where(TranscriptList.id==transcript_id)
                    .values(status='processing',processing_started_at=TimeService.taipei_now())
                )
                await db.commit()
                await _broadcast_update(transcript_id,db)

                # yt-dlp 下載音訊
                file_bytes,filename = await _download_youtube_video(audio_url)
                ext = os.path.splitext(filename)[1].lstrip('.').lower() or 'mp3'
                await db.execute(
                    update(TranscriptList)
                    .where(TranscriptList.id==transcript_id)
                    .values(audio_file_name=filename,audio_file_type=ext,file_size=len(file_bytes))
                )
                await db.commit()
                await _broadcast_update(transcript_id,db)
                logger.info(f'[Transcript #{transcript_id}] Downloaded: {filename} ({len(file_bytes)} bytes)')

                # 上傳原始音檔到 S3
                source_key = f'{S3_PREFIX}/{file_uuid}/source.{ext}'
                mime = _MIME_MAP.get(ext,'application/octet-stream')
                await S3Helper.upload_bytes(key=source_key,data=file_bytes,content_type=mime,bucket=S3_BUCKET)
                logger.info(f'[Transcript #{transcript_id}] Source uploaded to S3')

                # 轉 mp3 後送 Gemini 原始檔可能是 webm/mkv 等影片格式
                if ext == 'mp3':
                    gemini_bytes,gemini_name = file_bytes,filename
                else:
                    gemini_bytes = await _convert_to_mp3(file_bytes,ext)
                    gemini_name = os.path.splitext(filename)[0] + '.mp3'
                    logger.info(f'[Transcript #{transcript_id}] Converted to mp3 for Gemini ({len(gemini_bytes)} bytes)')

                # Gemini 三步驟轉譯管線
                final_text = await _run_transcript_pipeline(gemini_bytes,gemini_name,db)
                logger.info(f'[Transcript #{transcript_id}] Gemini pipeline done')

                # 上傳 transcript.json
                transcript_data = {'uuid': file_uuid,'model': _TRANSCRIPT_MODEL_NAME,'text': final_text}
                transcript_key = f'{S3_PREFIX}/{file_uuid}/transcript.json'
                await S3Helper.upload_json(key=transcript_key,data=transcript_data,bucket=S3_BUCKET)

                # 取得音檔時長
                duration = await _get_duration(file_bytes,ext)

                # 更新 DB 為 completed
                # 查詢 source_type，若為 crawler 則自動釋出
                _src_row = (await db.execute(
                    select(TranscriptList.source_type).where(TranscriptList.id==transcript_id)
                )).first()
                _upd_values = dict(
                    status='completed',duration=duration,
                    processing_completed_at=TimeService.taipei_now(),error_message=None
                )
                if _src_row and _src_row.source_type == 'crawler':
                    _upd_values['is_published'] = 1
                _upd_values['is_video_published'] = 1
                await db.execute(
                    update(TranscriptList)
                    .where(TranscriptList.id==transcript_id)
                    .values(**_upd_values)
                )
                await db.commit()
                await _broadcast_update(transcript_id,db)

                elapsed = round(time.perf_counter()-start_time,3)
                logger.info(f'[Transcript #{transcript_id}] Completed in {elapsed}s')

            except Exception as e:
                error_msg = str(e)
                logger.error(f'[Transcript #{transcript_id}] URL task failed: {error_msg}')
                await db.execute(
                    update(TranscriptList)
                    .where(TranscriptList.id==transcript_id)
                    .values(
                        status='failed',
                        error_message=error_msg[:2000],
                        processing_completed_at=TimeService.taipei_now()
                    )
                )
                await db.commit()
                await _broadcast_update(transcript_id,db)

async def _download_youtube_video(url: str)->tuple:
    """
    用 yt-dlp 下載 YouTube 原始影音檔（不轉檔）
    回傳 file_bytes, filename
    """
    with tempfile.TemporaryDirectory() as tmp_dir:
        output_template = os.path.join(tmp_dir,'%(title)s.%(ext)s')
        cmd = [
            'yt-dlp',
            '--no-playlist',
            '-o',output_template,
            '--no-warnings',
            '--extractor-args','youtubepot-bgutilhttp:base_url=http://pot-server:4416',
        ]
        # Webshare residential proxy
        if YT_PROXY:
            cmd += ['--proxy',YT_PROXY]
        cmd.append(url)

        # 重試最多 3 次 rotate proxy 每次換 IP
        last_err = ''
        for attempt in range(1,4):
            logger.info(f'yt-dlp attempt {attempt}/3: {" ".join(cmd)}')
            process = await asyncio.to_thread(
                subprocess.run,cmd,
                capture_output=True,text=True,timeout=1800
            )
            if process.returncode == 0:
                break
            last_err = process.stderr[:500]
            logger.warning(f'yt-dlp attempt {attempt}/3 failed: {last_err}')
            if attempt < 3:
                await asyncio.sleep(2)
        else:
            raise RuntimeError(f'yt-dlp failed after 3 attempts: {last_err}')

        # 找到下載的檔案（任何影音格式）
        files = [f for f in os.listdir(tmp_dir) if os.path.isfile(os.path.join(tmp_dir,f))]
        if not files:
            raise RuntimeError('yt-dlp 下載完成但找不到檔案')

        filepath = os.path.join(tmp_dir,files[0])
        with open(filepath,'rb') as f:
            file_bytes = f.read()

        clean_name = files[0].replace('/','_').replace('\\','_')
        return file_bytes,clean_name

async def _convert_to_mp3(file_bytes: bytes,ext: str)->bytes:
    """用 ffmpeg 將影音檔轉為 mp3（給 Gemini 用）"""
    with tempfile.NamedTemporaryFile(suffix=f'.{ext}',delete=False) as src:
        src.write(file_bytes)
        src_path = src.name

    mp3_path = src_path.rsplit('.',1)[0] + '.mp3'

    try:
        cmd = [
            'ffmpeg','-i',src_path,
            '-vn',
            '-acodec','libmp3lame',
            '-ab','192k',
            '-y',
            '-loglevel','error',
            mp3_path
        ]
        result = await asyncio.to_thread(
            subprocess.run,cmd,
            capture_output=True,text=True,timeout=300
        )
        if result.returncode != 0:
            raise RuntimeError(f'ffmpeg convert failed: {result.stderr[:500]}')

        with open(mp3_path,'rb') as f:
            return f.read()
    finally:
        for p in (src_path,mp3_path):
            try:
                os.unlink(p)
            except OSError:
                pass

async def _get_duration(file_bytes: bytes,ext: str)->float:
    """用 ffprobe 取得音檔/影片時長（秒）"""
    try:
        with tempfile.NamedTemporaryFile(suffix=f'.{ext}',delete=False) as tmp:
            tmp.write(file_bytes)
            tmp_path = tmp.name
        cmd = [
            'ffprobe','-v','quiet',
            '-print_format','json',
            '-show_format',
            tmp_path
        ]
        import json as _json
        result = await asyncio.to_thread(
            subprocess.run,cmd,
            capture_output=True,text=True,timeout=30
        )
        os.unlink(tmp_path)
        if result.returncode == 0:
            info = _json.loads(result.stdout)
            return round(float(info.get('format',{}).get('duration',0)),3)
    except Exception as e:
        logger.warning(f'ffprobe duration failed: {e}')
    return None

async def delete_transcript(db: AsyncSession,transcript_id: int)->dict:
    """刪除逐字稿(含 S3 檔案)"""
    stmt = select(TranscriptList).where(TranscriptList.id==transcript_id)
    record = (await db.execute(stmt)).scalar_one_or_none()
    if not record:
        return {'success': False,'detail': '找不到此筆資料'}

    # 刪除 S3 資料夾
    try:
        prefix = f'{S3_PREFIX}/{record.uuid}/'
        await S3Helper.delete_prefix(prefix=prefix,bucket=S3_BUCKET)
    except Exception as e:
        logger.warning(f'S3 delete failed for {record.uuid}: {e}')

    await db.execute(delete(TranscriptList).where(TranscriptList.id==transcript_id))
    await db.commit()

    return {'success': True,'detail': '已刪除'}

async def retry_transcript(db: AsyncSession,transcript_id: int)->dict:
    """重試失敗的逐字稿任務：重設狀態後背景重新轉譯"""
    stmt = select(TranscriptList).where(TranscriptList.id==transcript_id)
    record = (await db.execute(stmt)).scalar_one_or_none()
    if not record:
        return {'success': False,'detail': '找不到此筆資料'}

    file_uuid = record.uuid
    ext = record.audio_file_type or 'mp3'
    filename = record.audio_file_name or f'source.{ext}'

    # 重設狀態
    record.status = 'pending'
    record.error_message = None
    record.processing_started_at = None
    record.processing_completed_at = None
    await db.commit()

    # 背景執行
    # 判斷：若來源是 URL/Crawler 且尚未成功下載原始檔 (audio_file_name 為空)，則應走 _process_url_bg 重新下載
    if record.source_type in ['url', 'crawler'] and not record.audio_file_name and record.audio_url:
        logger.info(f'[Transcript #{transcript_id}] Retrying via _process_url_bg (re-download)')
        asyncio.create_task(_run_with_timeout(
            _process_url_bg(transcript_id, file_uuid, record.audio_url),
            transcript_id
        ))
    else:
        logger.info(f'[Transcript #{transcript_id}] Retrying via _process_retry_bg (S3 source)')
        asyncio.create_task(_process_retry_bg(transcript_id, file_uuid, ext, filename))

    return {'success': True,'detail': '已重新排入佇列，背景處理中'}

async def _process_retry_bg(transcript_id: int,file_uuid: str,ext: str,filename: str):
    """背景處理：從 S3 下載原始音檔並重新 Gemini 轉譯（獨立 DB session）"""
    async with _TRANSCRIPT_SEMAPHORE:
        logger.info(f'[Transcript #{transcript_id}] Acquired semaphore, starting retry')
        async with AsyncSessionLocal() as db:
            try:
                await db.execute(
                    update(TranscriptList)
                    .where(TranscriptList.id==transcript_id)
                    .values(status='processing',processing_started_at=TimeService.taipei_now())
                )
                await db.commit()
                await _broadcast_update(transcript_id,db)

                # 從 S3 下載原始音檔
                source_key = f'{S3_PREFIX}/{file_uuid}/source.{ext}'
                file_bytes = await S3Helper.download_bytes(key=source_key,bucket=S3_BUCKET)
                logger.info(f'[Transcript #{transcript_id}] Retry: downloaded source from S3')

                # Gemini 三步驟轉譯管線
                final_text = await _run_transcript_pipeline(file_bytes,filename,db)
                logger.info(f'[Transcript #{transcript_id}] Retry: pipeline done')

                # 上傳 transcript.json
                transcript_data = {'uuid': file_uuid,'model': _TRANSCRIPT_MODEL_NAME,'text': final_text}
                transcript_key = f'{S3_PREFIX}/{file_uuid}/transcript.json'
                await S3Helper.upload_json(key=transcript_key,data=transcript_data,bucket=S3_BUCKET)

                # 取得音檔時長
                duration = await _get_duration(file_bytes,ext)

                # 更新為 completed（crawler 來源自動釋出）
                _src_row = (await db.execute(
                    select(TranscriptList.source_type).where(TranscriptList.id==transcript_id)
                )).first()
                _upd_values = dict(
                    status='completed',duration=duration,
                    processing_completed_at=TimeService.taipei_now(),error_message=None
                )
                if _src_row and _src_row.source_type == 'crawler':
                    _upd_values['is_published'] = 1
                _upd_values['is_video_published'] = 1
                await db.execute(
                    update(TranscriptList)
                    .where(TranscriptList.id==transcript_id)
                    .values(**_upd_values)
                )
                await db.commit()
                await _broadcast_update(transcript_id,db)
                logger.info(f'[Transcript #{transcript_id}] Retry: completed')

            except Exception as e:
                error_msg = str(e)
                logger.error(f'[Transcript #{transcript_id}] Retry failed: {error_msg}')
                await db.execute(
                    update(TranscriptList)
                    .where(TranscriptList.id==transcript_id)
                    .values(
                        status='failed',
                        error_message=error_msg[:2000],
                        processing_completed_at=TimeService.taipei_now()
                    )
                )
                await db.commit()
                await _broadcast_update(transcript_id,db)

async def get_transcript_content(db: AsyncSession,transcript_id: int)->dict:
    """從 S3 取得逐字稿 JSON(text + segments)，同時回傳 stock_code / earnings_call_date"""
    stmt = select(
        TranscriptList.uuid,
        TranscriptList.status,
        TranscriptList.stock_code,
        TranscriptList.earnings_call_date
    ).where(TranscriptList.id==transcript_id)
    row = (await db.execute(stmt)).first()
    
    if not row:
        return {'success': False,'detail': '找不到此筆資料'}
    if row.status != 'completed':
        return {'success': False,'detail': '此任務尚未完成'}

    try:
        key = f'{S3_PREFIX}/{row.uuid}/transcript.json'
        data = await S3Helper.download_json(key=key,bucket=S3_BUCKET)
        return {
            'success': True,
            'data': {
                'text': data.get('text',''),
                'stock_code': row.stock_code or '',
                'earnings_call_date': row.earnings_call_date.strftime('%Y-%m-%d') if row.earnings_call_date else ''
            }
        }
    except Exception as e:
        logger.error(f'Download transcript content failed: {e}')
        return {'success': False,'detail': f'讀取失敗: {str(e)}'}

async def update_transcript_content(db: AsyncSession,transcript_id: int,new_text: str,updated_by: str = 'System',stock_code: str = None,earnings_call_date: str = None)->dict:
    """更新 S3 上的逐字稿內容，同時可選更新 stock_code / earnings_call_date"""
    stmt = select(TranscriptList.uuid,TranscriptList.status).where(TranscriptList.id==transcript_id)
    row = (await db.execute(stmt)).first()

    if not row:
        return {'success': False,'detail': '找不到此筆資料'}
    if row.status != 'completed':
        return {'success': False,'detail': '此任務尚未完成，無法編輯'}

    try:
        key = f'{S3_PREFIX}/{row.uuid}/transcript.json'
        data = await S3Helper.download_json(key=key,bucket=S3_BUCKET)
        data['text'] = new_text
        await S3Helper.upload_json(key=key,data=data,bucket=S3_BUCKET)

        upd_values = {'updated_by': updated_by}
        if stock_code is not None:
            upd_values['stock_code'] = stock_code.strip()
        if earnings_call_date is not None:
            upd_values['earnings_call_date'] = earnings_call_date

        await db.execute(
            update(TranscriptList)
            .where(TranscriptList.id==transcript_id)
            .values(**upd_values)
        )
        await db.commit()
        await _broadcast_update(transcript_id,db)
        return {'success': True,'detail': '已儲存'}
    except Exception as e:
        logger.error(f'Update transcript content failed: {e}')
        return {'success': False,'detail': f'儲存失敗: {str(e)}'}

async def update_transcript_meta(db: AsyncSession,transcript_id: int,stock_code: str = None,earnings_call_date: str = None,updated_by: str = 'System')->dict:
    """僅更新逐字稿的 stock_code / earnings_call_date 元資料"""
    stmt = select(TranscriptList.id).where(TranscriptList.id==transcript_id)
    row = (await db.execute(stmt)).first()
    if not row:
        return {'success': False,'detail': '找不到此筆資料'}

    upd_values = {'updated_by': updated_by}
    if stock_code is not None:
        upd_values['stock_code'] = stock_code.strip()
    if earnings_call_date is not None:
        upd_values['earnings_call_date'] = earnings_call_date

    try:
        await db.execute(
            update(TranscriptList)
            .where(TranscriptList.id==transcript_id)
            .values(**upd_values)
        )
        await db.commit()
        await _broadcast_update(transcript_id,db)
        return {'success': True,'detail': '已更新'}
    except Exception as e:
        logger.error(f'Update transcript meta failed: {e}')
        return {'success': False,'detail': f'更新失敗: {str(e)}'}

async def get_download_url(db: AsyncSession,transcript_id: int)->dict:
    """產生 S3 presigned URL 供下載原始音檔"""
    stmt = select(
        TranscriptList.uuid,
        TranscriptList.audio_file_type,
        TranscriptList.audio_file_name
    ).where(TranscriptList.id==transcript_id)
    row = (await db.execute(stmt)).first()
    if not row:
        return {'success': False,'detail': '找不到此筆資料'}

    try:
        ext = row.audio_file_type or 'mp3'
        key = f'{S3_PREFIX}/{row.uuid}/source.{ext}'
        download_name = row.audio_file_name or f'source.{ext}'
        url = await S3Helper.generate_presigned_url(
            key=key,bucket=S3_BUCKET,expires_in=3600,
            filename=download_name
        )
        return {'success': True,'url': url}
    except Exception as e:
        logger.error(f'Generate download URL failed: {e}')
        return {'success': False,'detail': f'產生下載連結失敗: {str(e)}'}

async def toggle_publish(db: AsyncSession,transcript_id: int,updated_by: str = 'System')->dict:
    """切換逐字稿的 API 釋出狀態"""
    stmt = select(TranscriptList.id,TranscriptList.is_published).where(TranscriptList.id==transcript_id)
    row = (await db.execute(stmt)).first()
    if not row:
        return {'success': False,'detail': '找不到此筆資料'}

    new_val = 0 if row.is_published else 1
    await db.execute(
        update(TranscriptList)
        .where(TranscriptList.id==transcript_id)
        .values(
            is_published=new_val,
            updated_by=updated_by
        )
    )
    await db.commit()
    return {'success': True,'is_published': bool(new_val)}

async def toggle_video_publish(db: AsyncSession,transcript_id: int,updated_by: str = 'System')->dict:
    """切換影片的 API 釋出狀態"""
    stmt = select(TranscriptList.id,TranscriptList.is_video_published).where(TranscriptList.id==transcript_id)
    row = (await db.execute(stmt)).first()
    if not row:
        return {'success': False,'detail': '找不到此筆資料'}

    new_val = 0 if row.is_video_published else 1
    await db.execute(
        update(TranscriptList)
        .where(TranscriptList.id==transcript_id)
        .values(
            is_video_published=new_val,
            updated_by=updated_by
        )
    )
    await db.commit()
    return {'success': True,'is_video_published': bool(new_val)}

async def create_manual_transcript(
    db: AsyncSession,
    stock_code: str,
    earnings_call_date: str,
    text: str = '',
    pdf_zh_bytes: bytes = None,pdf_zh_name: str = None,
    pdf_en_bytes: bytes = None,pdf_en_name: str = None,
    created_by: str = 'System'
)->dict:
    """
    手動新增逐字稿：逐字稿內容為手動輸入，PDF 僅作為附件儲存於 S3。
    source_type='manual'，is_published=0（需手動釋出）。
    """
    if not text.strip():
        return {'success': False,'detail': '逐字稿內容不能為空'}

    file_uuid = str(_uuid.uuid4())
    now = TimeService.taipei_now()

    try:
        # 上傳 transcript.json（手動輸入的文字內容）
        transcript_data = {'text': text.strip()}
        s3_key = f'{S3_PREFIX}/{file_uuid}/transcript.json'
        await S3Helper.upload_json(key=s3_key,data=transcript_data,bucket=S3_BUCKET)

        # 上傳 PDF 附件（中文/英文）
        _zh_name,_zh_type,_en_name,_en_type = await _upload_pdf_pair(file_uuid,pdf_zh_bytes,pdf_zh_name,pdf_en_bytes,pdf_en_name)

    except Exception as e:
        logger.error(f'S3 upload failed for manual transcript: {e}')
        return {'success': False,'detail': f'S3 上傳失敗: {str(e)}'}

    # 建立 DB 記錄
    record = TranscriptList(
        uuid=file_uuid,
        stock_code=stock_code.strip(),
        earnings_call_date=earnings_call_date,
        source_type='manual',
        pdf_zh_file_name=_zh_name,
        pdf_zh_file_type=_zh_type,
        pdf_en_file_name=_en_name,
        pdf_en_file_type=_en_type,
        status='completed',
        is_published=0,
        processing_started_at=now,
        processing_completed_at=now,
        created_by=created_by
    )
    db.add(record)
    await db.commit()
    await db.refresh(record)

    logger.info(f'[Transcript #{record.id}] Manual transcript created, uuid={file_uuid}')
    await _broadcast_update(record.id,db)

    return {
        'success': True,
        'detail': '手動新增成功',
        'data': {'id': record.id,'uuid': file_uuid}
    }
