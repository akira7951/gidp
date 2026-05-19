"""
INDEX
現金股息VS殖利率
"""
from fastapi import APIRouter,Query,Path

from app.api.services.pro import pro_dividend_service

router = APIRouter()

@router.get('/api/CashDVDYield_byYear/{stock_code}',summary='現金股息VS殖利率')
async def dividend_vs_yield(
    stock_code: str = Path(...,description='股票代碼 (e.g. 2317, MSFT)'),
    country: str = Query('TW',description='市場代碼 (TW / USA)')
):
    """
    **現金股息 VS 殖利率**

    取得歷史現金股息與殖利率資料，供前端圖表直接使用。

    - **台股**: stock_code = `2317`，自動組裝為 `2317:TWSE`，幣別 TWD
    - **美股**: stock_code = `MSFT:NasdaqGS`，幣別 USD
    - 時間區間: 1990 年至今
    - 殖利率公式: 現金股息 ÷ 年底股價 × 100
    """
    return await pro_dividend_service.get_dividend_vs_yield(stock_code,country)
