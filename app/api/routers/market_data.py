from fastapi import APIRouter,Query,Path
from typing import Optional,Literal

from app.api.services import market_data_service,exchange_rate_service
from app.schemas.commonResponse import AppResponse

router = APIRouter()

@router.get('/market/{stock_code}/historical-prices',summary='取得指定股票代碼在特定日期區間的歷史股價',response_model=AppResponse)
async def get_historical_prices(
    stock_code: str = Path(...,description='股票代碼 (exp: TSM、AAPL、MSFT、MSFT:NasdaqGS、NVDA、SPGI)'),
    start_date: str = Query(...,example='12/01/2024',pattern=r'^\d{2}/\d{2}/\d{4}$',description='開始日期 (MM/DD/YYYY)'),
    end_date: str = Query(...,example='12/31/2024',pattern=r'^\d{2}/\d{2}/\d{4}$',description='結束日期 (MM/DD/YYYY)'),
    currency: Optional[str] = Query('USD',description='幣別代碼 (exp: TWD、USD、JPY)'),
    frequency: Literal['DAILY','WEEKLY','MONTHLY','QUARTERLY','YEARLY'] = Query('DAILY',description='資料頻率')
):
    """
    **取得指定股票代碼在特定日期區間的歷史股價**
    
    回傳資料包含：Open, High, Low, Close, Volume 等欄位
    
    - **stock_code**: 支援美股代碼 (如 `AAPL`) 或含有交易所後綴的代碼
    - **Format**: 日期必須嚴格遵守 `MM/DD/YYYY` 格式以符合 SPGMI SDK 要求
    """
    return await market_data_service.get_historical_stock_prices(
        tickers=[stock_code],start_date=start_date,end_date=end_date,currency=currency,frequency=frequency
    )

@router.get('/market/{stock_code}/estimates',summary='取得分析師年營收與財務預估 (Revenue, EPS, EBITDA)',response_model=AppResponse)
async def get_financial_estimates(
    stock_code: str = Path(...,description='股票代碼 (exp: TSM、AAPL、MSFT、MSFT:NasdaqGS、NVDA、SPGI)')
):
    """
    **取得分析師對該公司的財務預估數據**
    
    回傳資料包含不同財政期間 (Fiscal Periods: FY, FQ, NTM) 的預估值：
    
    - **IQ_REVENUE_EST_CIQ**: 營收預估 (Revenue Estimate)
    - **IQ_EPS_NORM_EST_CIQ**: 每股盈餘預估 (EPS Estimate)
    - **IQ_EBITDA_EST_CIQ**: EBITDA 預估
    - **IQ_FY / IQ_FQ**: 對應的財政年度或季度
    """
    return await market_data_service.get_estimates(tickers=[stock_code])

@router.get('/exchange-rate/realtime',summary='取得即時匯率 (Crypto & Physical)',response_model=AppResponse)
def get_realtime_exchange_rate(
    from_currency: str = Query(...,description='來源貨幣代碼 (exp: BTC, ETH, USD)',example='BTC'),
    to_currency: str = Query(...,description='目標貨幣代碼 (exp: USD, JPY, EUR)',example='USD')   
):
    """
    **取得指定貨幣對的即時匯率**

    支援加密貨幣 (Cryptocurrency) 與實體法幣 (Physical Currency) 之間的換算。
    
    回傳資料包含：
    - **exchange_rate**: 即時匯率
    - **bid_price / ask_price**: 買入/賣出價
    - **last_refreshed**: 最後更新時間 (UTC)
    
    - **from_currency**: 來源貨幣 (如 `BTC`, `USD`)
    - **to_currency**: 目標貨幣 (如 `USD`, `JPY`)
    """
    return exchange_rate_service.current_exchage_rate(
        from_currency=from_currency,
        to_currency=to_currency
    )
