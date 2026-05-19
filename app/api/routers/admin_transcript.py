from fastapi import APIRouter,Depends,Request,UploadFile,File,Form
from fastapi.responses import HTMLResponse,JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_read_db,get_db
from app.api.services import admin_transcript_service

router = APIRouter()

def _get_username(request: Request)->str:
    """從 request.state.user 取得操作者名稱"""
    if hasattr(request.state,'user') and request.state.user:
        return request.state.user.get('name') or request.state.user.get('sub') or 'System'
    return 'System'

@router.get('',summary='Transcript index',response_class=HTMLResponse)
async def transcript_index(
    request: Request,
    db: AsyncSession = Depends(get_read_db)
):
    return await admin_transcript_service.transcript_index(request=request,db=db)

@router.put('/prompts',summary='更新 prompts')
async def save_prompts(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    payload = await request.json()
    result = await admin_transcript_service.save_prompts(payload=payload,db=db)
    return JSONResponse(content=result)

@router.post('/upload',summary='上傳音檔並轉譯逐字稿')
async def upload_transcript(
    request: Request,
    file: UploadFile = File(...),
    stock_code: str = Form(...),
    earnings_call_date: str = Form(...),
    is_exclusive: str = Form('false'),
    pdf_file_zh: UploadFile = File(None),
    pdf_file_en: UploadFile = File(None),
    db: AsyncSession = Depends(get_db)
):
    """
    上傳音檔 → Groq 轉譯 → S3 儲存 → 更新 DB
    """
    file_bytes = await file.read()
    pdf_zh_bytes,pdf_zh_name = None,None
    pdf_en_bytes,pdf_en_name = None,None
    if pdf_file_zh and pdf_file_zh.filename:
        pdf_zh_bytes = await pdf_file_zh.read()
        pdf_zh_name = pdf_file_zh.filename
    if pdf_file_en and pdf_file_en.filename:
        pdf_en_bytes = await pdf_file_en.read()
        pdf_en_name = pdf_file_en.filename
    result = await admin_transcript_service.process_upload(
        db=db,
        file_bytes=file_bytes,
        filename=file.filename,
        stock_code=stock_code,
        earnings_call_date=earnings_call_date,
        is_exclusive=(is_exclusive.lower() == 'true'),
        created_by=_get_username(request),
        pdf_zh_bytes=pdf_zh_bytes,pdf_zh_name=pdf_zh_name,
        pdf_en_bytes=pdf_en_bytes,pdf_en_name=pdf_en_name
    )
    return JSONResponse(content=result)


@router.post('/batch',summary='批次建立 URL 逐字稿任務')
async def create_transcript(
    request: Request,
    stock_code: str = Form(...),
    earnings_call_date: str = Form(...),
    audio_url: str = Form(...),
    is_exclusive: str = Form('false'),
    pdf_file_zh: UploadFile = File(None),
    pdf_file_en: UploadFile = File(None),
    db: AsyncSession = Depends(get_db)
):
    """
    批次建立 URL 來源的逐字稿任務（支援可選中文/英文 PDF 附件）
    """
    pdf_zh_bytes,pdf_zh_name = None,None
    pdf_en_bytes,pdf_en_name = None,None
    if pdf_file_zh and pdf_file_zh.filename:
        pdf_zh_bytes = await pdf_file_zh.read()
        pdf_zh_name = pdf_file_zh.filename
    if pdf_file_en and pdf_file_en.filename:
        pdf_en_bytes = await pdf_file_en.read()
        pdf_en_name = pdf_file_en.filename
    payload = {
        'stock_code': stock_code,
        'earnings_call_date': earnings_call_date,
        'audio_url': audio_url,
        'is_exclusive': is_exclusive.lower() == 'true',
        'created_by': _get_username(request)
    }
    result = await admin_transcript_service.create_url_task(
        db=db,payload=payload,
        pdf_zh_bytes=pdf_zh_bytes,pdf_zh_name=pdf_zh_name,
        pdf_en_bytes=pdf_en_bytes,pdf_en_name=pdf_en_name
    )
    return JSONResponse(content=result)

@router.post('/manual',summary='手動新增逐字稿')
async def create_manual_transcript(
    request: Request,
    stock_code: str = Form(...),
    earnings_call_date: str = Form(...),
    text: str = Form(''),
    pdf_file_zh: UploadFile = File(None),
    pdf_file_en: UploadFile = File(None),
    db: AsyncSession = Depends(get_db)
):
    """
    手動新增逐字稿：直接輸入文字內容或上傳 PDF
    """
    pdf_zh_bytes,pdf_zh_name = None,None
    pdf_en_bytes,pdf_en_name = None,None
    if pdf_file_zh and pdf_file_zh.filename:
        pdf_zh_bytes = await pdf_file_zh.read()
        pdf_zh_name = pdf_file_zh.filename
    if pdf_file_en and pdf_file_en.filename:
        pdf_en_bytes = await pdf_file_en.read()
        pdf_en_name = pdf_file_en.filename
    result = await admin_transcript_service.create_manual_transcript(
        db=db,
        stock_code=stock_code,
        earnings_call_date=earnings_call_date,
        text=text,
        pdf_zh_bytes=pdf_zh_bytes,pdf_zh_name=pdf_zh_name,
        pdf_en_bytes=pdf_en_bytes,pdf_en_name=pdf_en_name,
        created_by=_get_username(request)
    )
    return JSONResponse(content=result)

@router.delete('/{transcript_id}',summary='刪除逐字稿')
async def delete_transcript(
    transcript_id: int,
    db: AsyncSession = Depends(get_db)
):
    result = await admin_transcript_service.delete_transcript(db=db,transcript_id=transcript_id)
    return JSONResponse(content=result)

@router.post('/{transcript_id}/retry',summary='重試逐字稿')
async def retry_transcript(
    transcript_id: int,
    db: AsyncSession = Depends(get_db)
):
    result = await admin_transcript_service.retry_transcript(db=db,transcript_id=transcript_id)
    return JSONResponse(content=result)

@router.get('/{transcript_id}/content',summary='取得逐字稿內容')
async def get_transcript_content(
    transcript_id: int,
    db: AsyncSession = Depends(get_read_db)
):
    result = await admin_transcript_service.get_transcript_content(db=db,transcript_id=transcript_id)
    return JSONResponse(content=result)

@router.put('/{transcript_id}/content',summary='更新逐字稿內容')
async def update_transcript_content(
    transcript_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    payload = await request.json()
    result = await admin_transcript_service.update_transcript_content(
        db=db,transcript_id=transcript_id,new_text=payload.get('text',''),
        updated_by=_get_username(request),
        stock_code=payload.get('stock_code'),
        earnings_call_date=payload.get('earnings_call_date')
    )
    return JSONResponse(content=result)

@router.get('/download/{transcript_id}',summary='下載原始音檔')
async def download_transcript(
    transcript_id: int,
    db: AsyncSession = Depends(get_read_db)
):
    result = await admin_transcript_service.get_download_url(db=db,transcript_id=transcript_id)
    return JSONResponse(content=result)

@router.patch('/{transcript_id}/publish',summary='切換 API 釋出狀態')
async def toggle_publish(
    transcript_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    result = await admin_transcript_service.toggle_publish(db=db,transcript_id=transcript_id,updated_by=_get_username(request))
    return JSONResponse(content=result)

@router.patch('/{transcript_id}/video_publish',summary='切換影片 API 釋出狀態')
async def toggle_video_publish(
    transcript_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    result = await admin_transcript_service.toggle_video_publish(db=db,transcript_id=transcript_id,updated_by=_get_username(request))
    return JSONResponse(content=result)
