from fastapi import APIRouter,Depends,Path,Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.commonResponse import AppResponse
from app.schemas.adminSchedule import ScheduleCreate,ScheduleBatch,DescriptionUpdate
from app.core.database import get_read_db,get_db
from app.api.services import admin_schedule_service

router = APIRouter()

# --- Page Route ---
@router.get('/company/description',summary='Business Description Translate Page',response_class=HTMLResponse)
async def company_description_page(
    request: Request,
    db: AsyncSession = Depends(get_read_db)
):
    return await admin_schedule_service.description_translate_index(request=request,db=db)

# --- API Routes ---
# 單筆新增
@router.post('/company/description',summary='Add Single Schedule',response_model=AppResponse)
async def add_single_schedule(
    body: ScheduleCreate,
    db: AsyncSession = Depends(get_db)
):
    return await admin_schedule_service.add_single_schedule(cid=body.cid,db=db)

# 批次新增
@router.post('/company/description/batch',summary='Add Batch Schedules',response_model=AppResponse)
async def add_batch_schedules(
    body: ScheduleBatch,
    db: AsyncSession = Depends(get_db)
):
    return await admin_schedule_service.add_batch_schedules(cids=body.cids,db=db)

# 批次刪除
@router.delete('/company/description/batch',summary='Delete Batch Schedules by CID',response_model=AppResponse)
async def delete_batch_schedules(
    body: ScheduleBatch,
    db: AsyncSession = Depends(get_db)
):
    return await admin_schedule_service.delete_batch_schedules(cids=body.cids,db=db)

# 全部刪除
@router.delete('/company/description/all',summary='Delete All Schedules',response_model=AppResponse)
async def delete_all_schedules(
    db: AsyncSession = Depends(get_db)
):
    return await admin_schedule_service.delete_all_schedules(db=db)

# Action - 刪除
@router.delete('/company/description/{cid}',summary='Delete Single Schedule',response_model=AppResponse)
async def delete_single_schedule(
    cid = Path(...,description='Company ID'),
    db: AsyncSession = Depends(get_db)
):
    return await admin_schedule_service.delete_single_schedule(cid=cid,db=db)

# preview 公司介紹
@router.get('/company/{cid}/description',summary='Get Company Description',response_model=AppResponse)
async def get_company_description(
    cid: int = Path(...,description='Company ID'),
    db: AsyncSession = Depends(get_read_db)
):
    return await admin_schedule_service.get_company_description(cid=cid,db=db)

# 人工編輯 - 公司中文簡介
@router.put('/company/{cid}/description',summary='Update Company Description ZH',response_model=AppResponse)
async def update_company_description(
    body: DescriptionUpdate,
    cid: int = Path(...,description='Company ID'),
    db: AsyncSession = Depends(get_db)
):
    return await admin_schedule_service.update_company_description(
        cid=cid,
        short_desc_zh=body.short_desc_zh,
        long_desc_zh=body.long_desc_zh,
        db=db
    )
