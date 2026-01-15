from fastapi import APIRouter,Depends,Path,Query,Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.commonResponse import AppResponse
from app.core.database import get_read_db
from app.api.services import company_info_service

router = APIRouter()

@router.get('',summary='Company basic Infomation',response_class=HTMLResponse)
async def compan_info(
    request: Request,
    db: AsyncSession = Depends(get_read_db)
): 
    return await company_info_service.company_info_index(request=request,db=db)

@router.post('/exchange_list/{country_id}',summary='get exchange list by country',response_model=AppResponse)
async def exchange_list(
    country_id: int = Path(...,description='Country ID'),
    db: AsyncSession = Depends(get_read_db)
):
    return await company_info_service.get_exchange_list(country_id,db)

@router.post('/company',summary='get company list by exchange symbol & country id',response_model=AppResponse)
async def company_list(
    country_id: int = Query(...,description='Country ID'),
    symbol: str = Query(...,description='Exchange Symbol'),
    db: AsyncSession = Depends(get_read_db)
):
    return await company_info_service.get_company_list(country_id,symbol,db)

@router.get('/company/{cid}',summary='get company detail info',response_model=AppResponse)
async def company_detail(
    cid: int = Path(...,description='Company ID'),
    db: AsyncSession = Depends(get_read_db)
):
    return await company_info_service.get_company_detail(cid,db)

@router.get('/company/{cid}/products',summary='get product list',response_model=AppResponse)
async def get_product(
    cid: int = Path(...,description='Company ID'),
    db: AsyncSession = Depends(get_read_db)
):
    return await company_info_service.get_product_list(cid,db)

@router.get('/company/{cid}/competitors',summary='get competitor list',response_model=AppResponse)
async def get_competitor(
    cid: int = Path(...,description='Company ID'),
    db: AsyncSession = Depends(get_read_db)
):
    return await company_info_service.get_competitor(cid,db)

@router.get('/company/{cid}/events',summary='get event list',response_model=AppResponse)
async def get_event(
    cid: int = Path(...,description='Company ID'),
    future: bool = Query(...,description='Is Future'),
    db: AsyncSession = Depends(get_read_db)
):
    return await company_info_service.get_events(cid,future,db)
