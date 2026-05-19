from fastapi import HTTPException,status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select,func
import re,asyncio,time,logging

from app.core.config import S3_BUCKET, AWS_REGION
from app.models.transcripts import TranscriptList
from app.utils.s3_helper import S3Helper

logger = logging.getLogger(__name__)

S3_PREFIX = 'transcripts'

async def _extract_title(uuid: str)->str:
    """從 S3 transcript.json 取第一個 # 標題"""
    try:
        key = f'{S3_PREFIX}/{uuid}/transcript.json'
        s3_data = await S3Helper.download_json(key=key,bucket=S3_BUCKET)
        text = s3_data.get('text','')
        match = re.search(r'^#\s+(.+)',text,re.MULTILINE)
        if not match:
            return ''
        title = match.group(1).strip().replace('*','')
        return title
    except Exception as e:
        logger.warning(f'Extract title failed for {uuid}: {e}')
        return ''

async def transcript_list(stock_code: str = None,page: int = 1,page_size: int = 12,db: AsyncSession = None)->dict:
    """取得已完成的逐字稿列表，可依 stock_code 篩選，支援分頁"""
    start_time = time.perf_counter()

    # 基礎條件
    base_where = [
        TranscriptList.status=='completed',
        TranscriptList.is_published==1
    ]
    if stock_code:
        base_where.append(TranscriptList.stock_code==stock_code)

    # 計算總筆數
    count_query = select(func.count()).select_from(TranscriptList)
    for cond in base_where:
        count_query = count_query.where(cond)
    total = (await db.execute(count_query)).scalar() or 0

    # 分頁參數
    total_pages = max(1,(total+page_size-1)//page_size)
    offset = (page-1)*page_size

    # 查詢資料
    query = (
        select(
            TranscriptList.uuid,
            TranscriptList.stock_code,
            TranscriptList.earnings_call_date,
            TranscriptList.pdf_zh_file_name,
            TranscriptList.audio_url,
            TranscriptList.source_type,
            TranscriptList.audio_file_type,
            TranscriptList.is_video_published,
            TranscriptList.pdf_en_file_name
        )
        .order_by(TranscriptList.earnings_call_date.desc())
        .offset(offset)
        .limit(page_size)
    )
    for cond in base_where:
        query = query.where(cond)

    result = (await db.execute(query)).all()

    titles = await asyncio.gather(*[_extract_title(row.uuid) for row in result])

    data = []
    for row,title in zip(result,titles):
        # is_video_published=0 或 audio_url 為空 → has_video=None
        if not row.is_video_published or not row.audio_url:
            has_video = False
        else:
            has_video = True
        data.append({
            'uuid': row.uuid,
            'stock_code': row.stock_code,
            'earnings_call_date': row.earnings_call_date.strftime('%Y-%m-%d') if row.earnings_call_date else None,
            'title': title,
            'has_transcript': True,
            'has_pdf': bool(row.pdf_zh_file_name or row.pdf_en_file_name),
            'has_video': has_video
        })

    msg = f'Found {total} transcript(s)' + (f' for {stock_code}' if stock_code else '')

    return {
        'success': True,
        'message': msg,
        'elapsed_seconds': round(time.perf_counter()-start_time,3),
        'pagination': {
            'page': page,
            'page_size': page_size,
            'total': total,
            'total_pages': total_pages
        },
        'data': data
    }

async def transcript_content(
    transcript_uuid: str,
    db: AsyncSession,
    include_pdf_zh: bool = False,
    include_pdf_en: bool = False
)->dict:
    """依 uuid 取得 S3 上的逐字稿內容，可選帶出中文 PDF、英文 PDF、影片連結"""
    start_time = time.perf_counter()

    stmt = select(
        TranscriptList.uuid,
        TranscriptList.stock_code,
        TranscriptList.earnings_call_date,
        TranscriptList.audio_url,
        TranscriptList.pdf_zh_file_name,
        TranscriptList.pdf_zh_file_type,
        TranscriptList.pdf_en_file_name,
        TranscriptList.pdf_en_file_type,
        TranscriptList.status,
        TranscriptList.audio_file_type,
        TranscriptList.source_type,
        TranscriptList.is_video_published
    ).where(
        TranscriptList.uuid==transcript_uuid,
        TranscriptList.is_published==1
    )

    row = (await db.execute(stmt)).first()

    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='Transcript not found'
        )
    if row.status != 'completed':
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Transcript is not completed yet'
        )

    try:
        key = f'{S3_PREFIX}/{row.uuid}/transcript.json'
        s3_data = await S3Helper.download_json(key=key,bucket=S3_BUCKET)
    except Exception as e:
        logger.error(f'Download transcript content failed: {e}')
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Failed to retrieve transcript content: {str(e)}'
        )

    data = {
        'uuid': row.uuid,
        'stock_code': row.stock_code,
        'earnings_call_date': row.earnings_call_date.strftime('%Y-%m-%d') if row.earnings_call_date else None,
        'text': s3_data.get('text',''),
        'pdf_zh_url': None,
        'pdf_en_url': None,
        'video_url': None
    }

    # 中文 PDF/PPTX presigned URL
    if include_pdf_zh:
        ext = row.pdf_zh_file_type or 'pdf'  # pdf / pptx
        pdf_zh_key = f'{S3_PREFIX}/{row.uuid}/briefing_zh.{ext}'
        if await S3Helper.exists(key=pdf_zh_key,bucket=S3_BUCKET):
            data['pdf_zh_url'] = await S3Helper.generate_presigned_url(
                key=pdf_zh_key,bucket=S3_BUCKET,
                filename=row.pdf_zh_file_name or f'briefing_zh.{ext}',
                inline=(ext == 'pdf')
            )

    # 英文 PDF presigned URL
    if include_pdf_en:
        ext_en = row.pdf_en_file_type or 'pdf'
        pdf_en_key = f'{S3_PREFIX}/{row.uuid}/briefing_en.{ext_en}'
        if await S3Helper.exists(key=pdf_en_key,bucket=S3_BUCKET):
            data['pdf_en_url'] = await S3Helper.generate_presigned_url(
                key=pdf_en_key,bucket=S3_BUCKET,
                filename=row.pdf_en_file_name or f'briefing_en.{ext_en}',
                inline=(ext_en == 'pdf')
            )

    # 影片連結 (需檢查釋出狀態)
    if row.is_video_published == 1:
        if row.source_type == 'upload' and row.audio_file_type:
            # 直接使用 S3 原始網址 (不經過 Domain 遮罩與預簽名)
            data['video_url'] = f'https://{S3_BUCKET}.s3.{AWS_REGION}.amazonaws.com/{S3_PREFIX}/{row.uuid}/source.{row.audio_file_type}'
        else:
            data['video_url'] = row.audio_url

    return {
        'success': True,
        'message': 'Transcript content retrieved successfully',
        'elapsed_seconds': round(time.perf_counter()-start_time,3),
        'data': data
    }
