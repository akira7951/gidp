from fastapi import APIRouter,Depends,Request,UploadFile,File
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.commonResponse import SyncResponse
from app.core.database import get_read_db,get_db
from app.api.services import admin_va_service

router = APIRouter()

# --- Page Route ---
@router.get('',summary='Visiblealpha 資料同步 index',response_class=HTMLResponse)
async def va_page(
    request: Request,
    db: AsyncSession = Depends(get_read_db)
):
    return await admin_va_service.va_index(request=request,db=db)

@router.post('/upload-va-company',summary='上傳 VA Excel 同步文件',response_model=SyncResponse)
async def upload_va_document(
    file: UploadFile = File(...,description='VA cid 同步 Excel 文件'),
    db: AsyncSession = Depends(get_db),
):
    return await admin_va_service.upload_document(db,file)
