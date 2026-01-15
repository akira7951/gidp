from fastapi import APIRouter,Depends,Query
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from datetime import datetime

from app.adapters.snowflake_client import get_sf_engine
from app.core.database import get_db
from app.schemas.commonResponse import AppResponse
from app.api.services import (
    sync_data_service,
    sync_company_service,
    sync_product_service,
    sync_description_service,
    sync_corporate_service,
    sync_competitor_service,
    sync_twse_stock_service
)

router = APIRouter()

@router.post('/master_country',summary='Synchronize and update country information',response_model=AppResponse)
async def sync_country_master_data(
    sf_engine: Session = Depends(get_sf_engine),
    db: AsyncSession = Depends(get_db)
):
    """
    Update country codes, regions, and names
    """
    return await sync_data_service.country_data(sf_engine,db)

@router.post('/master_industry',summary='Synchronize and update industry information',response_model=AppResponse)
async def sync_simple_industry(
    sf_engine: Session = Depends(get_sf_engine),
    db: AsyncSession = Depends(get_db)
):
    """
    Update industry description and ID
    """
    return await sync_data_service.simple_industry(sf_engine,db)

@router.post('/master_exchange',summary='Synchronize and update exchange information',response_model=AppResponse)
async def sync_exchange_data(
    sf_engine: Session = Depends(get_sf_engine),
    db: AsyncSession = Depends(get_db)
):
    """
    Update symbol country currency
    """
    return await sync_data_service.exchange_info(sf_engine,db)

@router.post('/master_tickers',summary='Synchronize and update Tickers',response_model=AppResponse)
async def sync_ticker_data(
    sf_engine: Session = Depends(get_sf_engine),
    db: AsyncSession = Depends(get_db)
):
    """
    Update & insert tickers
    """
    return await sync_data_service.sync_tickers(sf_engine,db)

@router.post('/status_type',summary='Synchronize and update status',response_model=AppResponse)
async def sync_status_and_type(
    sf_engine: Session = Depends(get_sf_engine),
    db: AsyncSession = Depends(get_db)
):
    """
    Update company status & type list
    """
    return await sync_data_service.sync_status_and_type(sf_engine,db)

@router.post('/company_profile',summary='Synchronize and update company information',response_model=AppResponse)
async def sync_company_data(
    sf_engine: Session = Depends(get_sf_engine),
    db: AsyncSession = Depends(get_db)
):
    """
    Update company basic information
    """
    return await sync_company_service.sync_company_data(sf_engine,db)

@router.post('/company_competitors',summary='Synchronize competitor',response_model=AppResponse)
async def sync_competitor(
    sf_engine: Session = Depends(get_sf_engine),
    db: AsyncSession = Depends(get_db)
):
    """
    Update company's competitors
    """
    return await sync_competitor_service.sync_competitor(sf_engine,db)

@router.post('/company_products',summary='Synchronize products',response_model=AppResponse)
async def sync_products(
    sf_engine: Session = Depends(get_sf_engine),
    db: AsyncSession = Depends(get_db)
):
    """
    Update company's products
    """
    return await sync_product_service.sync_product(sf_engine,db)

@router.post('/company_description_legacy',summary='Synchronize Company Description',response_model=AppResponse)
async def sync_description(
    sf_engine: Session = Depends(get_sf_engine),
    db: AsyncSession = Depends(get_db)
):
    """"
    Update company's short & long description
    """
    return await sync_description_service.sync_description(sf_engine,db)

@router.post('/corporate_event',summary='Synchronize Corporate Event',response_model=AppResponse)
async def sync_corporate_event(
    sf_engine: Session = Depends(get_sf_engine),
    db: AsyncSession = Depends(get_db),
    start_at: Optional[datetime] = Query(None,description='Start date (YYYY-MM-DD)'),
    end_at: Optional[datetime] = Query(None,description='End date (YYYY-MM-DD)')
):
    """
    Synchronize Corporate Event
    
    - If `start_at` and `end_at` are *not provided*, the system will
      automatically compute:
      
        • start_at = First day of the current month (00:00:00, Taipei time)
        
        • end_at   = First day of the next month (00:00:00, Taipei time)

    - If provided, both values must follow ISO format (YYYY-MM-DD)
    """
    return await sync_corporate_service.sync_corporate_events(sf_engine,db,start_at=start_at,end_at=end_at)

@router.post('/twse_stock',summary='TWSE 股票代碼同步',response_model=AppResponse)
async def sync_twse_stocks(db: AsyncSession = Depends(get_db)):
    return await sync_twse_stock_service.sync_twse_stocks(db)
