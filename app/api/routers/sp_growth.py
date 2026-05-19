from fastapi import APIRouter, Query, Path
from typing import List
from enum import Enum
from datetime import date as _date

from app.api.services import sp_growth_service
from app.schemas.commonResponse import AppResponse

router = APIRouter()

class PeriodType(str, Enum):
    FY, FQ, CY, CQ = 'FY', 'FQ', 'CY', 'CQ'

STOCK_CODE_DESC = '股票代碼 (e.g. AAPL, TSLA, MSFT:NasdaqGS)'
CURRENCY_DESC = '幣別代碼 (e.g. USD, TWD, JPY)'

# Growth Analysis
@router.get('/financials/{stock_code}/growth-analysis', summary='成長分析 (Growth Analysis)', response_model=AppResponse)
async def get_growth_analysis(
    stock_code: str = Path(..., description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=12, description='指定回傳欄位 (必填，最多12個)。例如: profit_cagr_5y, avg_roa_5y'),
    currency: str = Query('USD', description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.FY, description='期間類型：FY (會計年度) / FQ (會計季度) / CY (日曆年) / CQ (日曆季)'),
    period_count: int = Query(10, ge=1, le=40, description='期間數量 (1~40)'),
):
    """
    **取得成長分析指標數據**

    系統計算 CAGR (複合年增率)、YoY (年增率)、5年均值、TTM (近四季) 成長指標。

    ### 📝 CAGR (複合年增率)
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `profit_cagr_5y` | 淨利 5年 CAGR % | ((NI_Y / NI_Y-5)^(1/5) - 1) × 100 |

    ### 📝 YoY (年增率 / 百分點變化)
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `op_income_yoy` | 營業利益年增率 % | (OI_curr - OI_prev) / abs(OI_prev) × 100 |
    | `return_on_total_cap_yoy` | 總資本報酬率 YoY ppt | ROTC_curr - ROTC_prev |
    | `stock_capital_growth_yoy` | 權益年增率 % | (Eq_curr / Eq_prev - 1) × 100 |

    ### 📝 5年均值
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `avg_roa_5y` | ROA 5年平均 % | 近5年度 ROA 平均 |
    | `avg_roe_5y` | ROE 5年平均 % | 近5年度 ROE 平均 |
    | `avg_op_profit_5y_q` | 各季營業利益 5年均值 | 各季近5年同季 OperatingIncome 平均 |

    ### 📝 TTM (近四季)
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `roa_parent_ttm` | ROA TTM % | sum(近4季 NI) / avg(TA) × 100 |
    | `roe_parent_ttm` | ROE TTM % | sum(近4季 NI) / avg(TE) × 100 |
    | `op_ttm_growth` | 營業利益 TTM 成長率 % | (近4Q - 前4Q) / abs(前4Q) × 100 |
    | `daily_close` | 期間收盤價 | |
    """
    return await sp_growth_service.get_growth_analysis(stock_code, metrics, currency, period_type.value, period_count)

@router.get('/financials/{stock_code}/monthly-revenue', summary='月營收分析 (Monthly Revenue)', response_model=AppResponse)
async def get_monthly_revenue(
    stock_code: str = Path(..., description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=15, description='指定回傳欄位 (必填，最多15個)。例如: monthly_rev_current, revenue_yoy_monthly'),
    currency: str = Query('USD', description=CURRENCY_DESC),
    period_count: int = Query(36, ge=1, le=120, description='回傳月數 (1~120)，預設 36 個月'),
):
    """
    **取得月營收分析指標數據 (每月一筆 row)**

    系統取季度 Revenue 均分到每月 (Revenue / 3)，回傳月度 row。
    台股接入後將使用實際月營收數據。

    回傳欄位包含 `calendar_year` 和 `calendar_month` 作為期間識別。

    ### 📝 基礎月營收
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `monthly_rev_current` | 模擬月營收 | 季度 Revenue / 3 |

    ### 📝 YoY / MoM
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `revenue_yoy_monthly` | 月營收年增率 % | (當月 - 去年同月) / abs(去年同月) × 100 |
    | `revenue_mom` | 月營收月增率 % | (當月 - 上月) / abs(上月) × 100 |
    | `revenue_ytd_yoy` | YTD 營收年增率 % | (YTD_curr - YTD_prev) / abs(YTD_prev) × 100 |

    ### 📝 移動平均 / 累計
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `monthly_rev_3m_avg` | 近3個月月營收平均 | sum(近3月) / 3 |
    | `monthly_rev_12m_avg` | 近12個月月營收平均 | sum(近12月) / 12 |
    | `monthly_rev_3m_cumulative` | 近3個月月營收加總 | sum(近3月) |
    | `monthly_rev_12m_cumulative` | 近12個月月營收加總 | sum(近12月) |

    ### 📝 加總 YoY
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `monthly_rev_12m_total_yoy` | 近12個月營收加總 YoY % | (近12M / 去年同期12M - 1) × 100 |
    | `monthly_rev_3m_cum_yoy` | 近3個月營收加總 YoY % | (近3M / 去年同期3M - 1) × 100 |
    | `monthly_rev_12m_cum_yoy` | 近12個月營收累計 YoY % | 同 12M Total YoY |

    ### 📝 YTD (年初至今)
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `monthly_rev_ytd` | 年初至今月營收累計 | 同年1月到當月加總 |
    | `monthly_rev_ytd_yoy` | YTD 營收年增率 % | (YTD_curr - YTD_prev) / abs(YTD_prev) × 100 |
    """
    return await sp_growth_service.get_monthly_revenue(stock_code, metrics, currency, 'CQ', period_count)

@router.get(
    '/financials/{stock_code}/yearly-comparison',
    summary='歷年比較 (Yearly Comparison)',
    response_model=AppResponse,
)
async def get_yearly_comparison(
    stock_code: str = Path(..., description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=18, description='指定回傳欄位 (必填，最多18個)。例如: this_year_rev_monthly, y1_op_quarterly'),
    currency: str = Query('USD', description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.FQ, description='期間類型：FQ (建議) / FY / CY / CQ'),
    period_count: int = Query(24, ge=1, le=100, description='期間數量 (1~100，建議 24=6年)'),
):
    """
    **取得歷年比較數據**

    取得當年度至前4年的月營收、季營業利益、季稅後淨利，以及5年平均值。
    每個指標值為 dict 格式：月營收 `{"01": val, "02": val, ...}`，季度 `{"Q1": val, ...}`。

    ### 📝 當年度
    | 代碼 | 說明 |
    | :--- | :--- |
    | `this_year_rev_monthly` | 當年度各月營收 (Revenue/3) |
    | `this_year_op_quarterly` | 當年度各季營業利益 |
    | `this_year_pat_quarterly` | 當年度各季稅後淨利 |

    ### 📝 前1~4年
    | 代碼 | 說明 |
    | :--- | :--- |
    | `y1_rev_monthly` / `y1_op_quarterly` / `y1_pat_quarterly` | 前1年 |
    | `y2_rev_monthly` / `y2_op_quarterly` / `y2_pat_quarterly` | 前2年 |
    | `y3_rev_monthly` / `y3_op_quarterly` / `y3_pat_quarterly` | 前3年 |
    | `y4_rev_monthly` / `y4_op_quarterly` / `y4_pat_quarterly` | 前4年 |

    ### 📝 5年平均
    | 代碼 | 說明 |
    | :--- | :--- |
    | `avg_rev_5y_monthly` | 前1~5年各月營收平均 |
    | `avg_op_5y_quarterly` | 前1~5年各季營業利益平均 |
    | `avg_pat_5y_quarterly` | 前1~5年各季稅後淨利平均 |
    """
    return await sp_growth_service.get_yearly_comparison(
        stock_code, metrics, currency, period_type.value, period_count
    )

# Dividend Analysis
@router.get('/financials/{stock_code}/dividend-analysis', summary='股息分析 (Dividend Analysis)', response_model=AppResponse)
async def get_dividend_analysis(
    stock_code: str = Path(..., description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=17, description='指定回傳欄位 (必填，最多17個)。例如: payout_ratio, consecutive_dividend_growth'),
    currency: str = Query('USD', description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.FY, description='期間類型：FY (會計年度) / FQ (會計季度) / CY (日曆年) / CQ (日曆季)'),
    period_count: int = Query(20, ge=1, le=40, description='期間數量 (1~40)，預設 20 年'),
):
    """
    **取得股息分析指標數據**

    系統並行取得財報數據與日股價，計算配息率、殖利率、股利成長、連續配息年數及基本面成長率。
    建議使用 `period_type=FY` 取得年度資料。

    ### 📝 現金股息
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `total_cash_dividend` | 年度現金股利 (每股) | 年度股利加總 |

    ### 📝 配息率 (Payout Ratio)
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `payout_ratio` | 配息率 % | Dividend[Y] / EPS[Y-1] × 100 |
    | `payout_ratio_avg_5y` | 配息率 5年平均 | 近5年 PayoutRatio 均值 |

    ### 📝 現金殖利率
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `cash_dvd_yield_yearly` | 年度現金殖利率 | DPS / 年底收盤價 × 100 |
    | `cash_dvd_yield_5y_avg` | 殖利率 5年滾動平均 | 近5年殖利率均值 |

    ### 📝 股息年增率
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `cash_dividend_yoy` | 現金股利 YoY % | (DPS_curr - DPS_prev) / abs(DPS_prev) × 100 |

    ### 📝 連續配息年數
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `consecutive_dividend_growth` | 連續成長年數 | 從最新年往回數 YoY > 0 的連續年數 |
    | `consecutive_dividend_decline` | 連續衰退年數 | 從最新年往回數 YoY < 0 的連續年數 |

    ### 📝 基本面成長率 (Fundamental Growth Rate)
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `fundamental_growth_rate` | 基本面成長率 % | (1 - PayoutRatio/100) × avg(ROE_5Y) |
    | `fundamental_growth_rate_optimism` | 樂觀成長率 % | (1 - PayoutRatio/100) × max(ROE_5Y) |
    | `fundamental_growth_rate_pessimism` | 悲觀成長率 % | (1 - PayoutRatio/100) × min(ROE_5Y) |

    > 💡 取最新值請用 `period_count=1`
    """
    return await sp_growth_service.get_dividend_analysis(stock_code, metrics, currency, period_type.value, period_count)
