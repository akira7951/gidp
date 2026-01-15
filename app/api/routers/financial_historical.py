from fastapi import APIRouter,Query,Path
from typing import Optional,List

from app.api.services import financials_historical_service
from app.schemas.commonResponse import AppResponse

router = APIRouter()

@router.get('/financials/{stock_code}/historical',summary='取得歷史財報數據 (損益表、資產負債表、現金流量表)',response_model=AppResponse)
async def get_financials_historical(
    stock_code: str = Path(...,description='股票代碼'),
    mnemonics: List[str] = Query(...,description='財報欄位代碼'),
    currency: Optional[str] = Query('USD',description='幣別代碼'),
    period_type: str = Query('IQ_FY-10',description='期間設定')
):
    """
    **取得指定股票的歷史財報數據**

    此接口整合了損益表、資產負債表、現金流量表及關鍵財務比率的歷史數據查詢。

    ---
    ### 參數說明

    **1. stock_code (股票代碼)**
    * 支援美股代碼，例如: `AAPL`, `TSM`
    * 支援含有交易所後綴的代碼，例如: `MSFT:NasdaqGS`

    **2. currency (幣別)**
    * 支援代碼: `USD`, `TWD`, `JPY`, `EUR`, `CNY`, `HKD`...等

    **3. period_type (期間設定)**
    * 格式: `[BaseType][Offset]`
    * **BaseType**:
        * `IQ_FY`: 財政年度 (Fiscal Year)
        * `IQ_FQ`: 財政季度 (Fiscal Quarter)
        * `IQ_LTM`: 近12個月 (Last 12 Months)
        * `IQ_YTD`: 年初至今 (Year to Date)
    * **Offset**: `-N` 代表前 N 期
    * **範例**:
        * `IQ_FY-10`: 取得近 10 年數據
        * `IQ_FQ-8`: 取得近 8 季數據

    **4. mnemonics (財報欄位代碼)**
    請從以下分類選擇所需的欄位代碼：

    * **時間與中繼資料**
        * `IQ_CAL_Y`: 曆年 (Calendar Year)
        * `IQ_CAL_Q`: 曆季 (Calendar Quarter)
        * `IQ_FY`: 財政年度
        * `IQ_FQ`: 財政季度
        * `IQ_REPORT_DATE`: 財報發布日

    * **損益表 (Income Statement)**
        * `IQ_TOTAL_REV`: 總營收 (Total Revenue)
        * `IQ_GP`: 毛利 (Gross Profit)
        * `IQ_OPER_INC`: 營業利益 (Operating Income)
        * `IQ_EBITDA`: 稅前息前折舊攤銷前獲利
        * `IQ_EBIT`: 稅前息前獲利
        * `IQ_NI`: 淨利 (Net Income)
        * `IQ_EPS_BASIC`: 基本每股盈餘
        * `IQ_EPS_DILUTED`: 稀釋每股盈餘

    * **資產負債表 (Balance Sheet)**
        * `IQ_TOTAL_ASSETS`: 總資產
        * `IQ_TOTAL_LIAB`: 總負債
        * `IQ_TOTAL_EQUITY`: 股東權益總額
        * `IQ_CASH_EQUIV`: 現金及約當現金
        * `IQ_TOTAL_DEBT`: 總債務
        * `IQ_NET_DEBT`: 淨債務
        * `IQ_BV_SHARE`: 每股淨值

    * **現金流量表 (Cash Flow)**
        * `IQ_CASH_OPER`: 營業現金流
        * `IQ_CASH_INVEST`: 投資現金流
        * `IQ_CASH_FINAN`: 籌資現金流
        * `IQ_CAPEX`: 資本支出
        * `IQ_FCF`: 自由現金流

    * **財務比率 (Ratios)**
        * `IQ_GROSS_MARGIN`: 毛利率 %
        * `IQ_EBITDA_MARGIN`: EBITDA Margin %
        * `IQ_NI_MARGIN`: 淨利率 %
        * `IQ_RETURN_ASSETS`: 資產報酬率 (ROA)
        * `IQ_RETURN_EQUITY`: 股東權益報酬率 (ROE)
        * `IQ_RETURN_CAPITAL`: 投資資本回報率 (ROIC)
    """
    return await financials_historical_service.get_financials_historical(
        identifiers=[stock_code],
        mnemonics=mnemonics,
        currency=currency,
        period_type=period_type
    )
