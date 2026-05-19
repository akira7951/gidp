import asyncio
from fastapi import APIRouter,Depends,Query
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from datetime import datetime,date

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
    sync_twse_stock_service,
    sync_twse_webpro_service,
    sync_mops_briefing_service,
    translate_service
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

@router.post('/twse_webpro_videos',summary='TWSE WebPro 站外 YouTube 影片爬蟲',response_model=AppResponse)
async def sync_twse_webpro_videos(
    start_date: Optional[str] = Query(None,description='開始日期 (YYYY-MM-DD)，預設今天'),
    end_date: Optional[str] = Query(None,description='結束日期 (YYYY-MM-DD)，預設今天')
):
    """
    從 TWSE WebPro 影音傳播網爬取站外 YouTube 影片連結，
    自動建立逐字稿背景任務（yt-dlp 下載 + Gemini 轉譯）。

    - 只抓取 `webLinkPath` 為 YouTube 的項目
    - `earnings_call_date` 取自 TWSE 清單上的 eventDate
    - `stock_code` 取自 API 的 agentUserName 或從活動名稱解析
    - 會自動跳過 DB 已存在相同 stock_code + date + url 的項目
    """
    today = date.today()
    try:
        sd = datetime.strptime(start_date,'%Y-%m-%d').date() if start_date else today
        ed = datetime.strptime(end_date,'%Y-%m-%d').date() if end_date else today
    except ValueError:
        return AppResponse(success=False,message='日期格式錯誤，請使用 YYYY-MM-DD')

    # 背景執行爬蟲
    asyncio.create_task(sync_twse_webpro_service.run_twse_webpro_crawl_bg(sd,ed))

    return AppResponse(
        success=True,
        message=f'TWSE WebPro 爬蟲任務已啟動 ({sd} ~ {ed})，背景處理中'
    )

@router.get('/twse_webpro_videos/status',summary='查詢 TWSE WebPro 爬蟲狀態',response_model=AppResponse)
async def get_twse_webpro_status():
    """查詢背景爬蟲任務是否正在執行、上次結果"""
    status = sync_twse_webpro_service.get_crawl_status()
    return AppResponse(
        success=True,
        message='執行中' if status['is_running'] else '閒置',
        data=status
    )

@router.post('/mops_briefings',summary='MOPS 法人說明會 PDF + 影音爬蟲',response_model=AppResponse)
async def sync_mops_briefings(
    start_date: Optional[str] = Query(None,description='開始日期 (YYYY-MM-DD)，預設今天'),
    end_date: Optional[str] = Query(None,description='結束日期 (YYYY-MM-DD)，預設今天')
):
    """
    從公開資訊觀測站（MOPS）爬取法人說明會一覽表資料：

    - 涵蓋上市(sii)、上櫃(otc)、興櫃(rotc)、公開發行(pub) 四個市場
    - 自動下載中文/英文 PDF 簡報並上傳至 S3
    - YouTube / mp4 影音連結自動建立逐字稿背景任務（yt-dlp + Gemini）
    - TWSE WebPro 連結跳過（已有獨立爬蟲處理）
    - 會自動跳過 DB 已存在的重複項目
    """
    today = date.today()
    try:
        sd = datetime.strptime(start_date,'%Y-%m-%d').date() if start_date else today
        ed = datetime.strptime(end_date,'%Y-%m-%d').date() if end_date else today
    except ValueError:
        return AppResponse(success=False,message='日期格式錯誤，請使用 YYYY-MM-DD')

    # 背景執行爬蟲
    asyncio.create_task(sync_mops_briefing_service.run_mops_crawl_bg(sd,ed))

    return AppResponse(
        success=True,
        message=f'MOPS 法說會爬蟲任務已啟動 ({sd} ~ {ed})，背景處理中'
    )

@router.get('/mops_briefings/status',summary='查詢 MOPS 法說會爬蟲狀態',response_model=AppResponse)
async def get_mops_briefings_status():
    """查詢 MOPS 法說會背景爬蟲任務是否正在執行、上次結果"""
    status = sync_mops_briefing_service.get_crawl_status()
    return AppResponse(
        success=True,
        message='執行中' if status['is_running'] else '閒置',
        data=status
    )

@router.post('/translate_description',summary='Translate Schedule Description',response_model=AppResponse)
async def translate_description(
    db: AsyncSession = Depends(get_db),
    limit: int = Query(20,description='Max records to process in this request to avoid timeout')
):
    return await translate_service.translate_company_descriptions(db=db,limit=limit)
