from fastapi import APIRouter, Query, Path
from typing import List
from enum import Enum

from app.api.services import sp_signals_service
from app.schemas.commonResponse import AppResponse

router = APIRouter()

class PeriodType(str, Enum):
    FY, FQ, CY, CQ = 'FY', 'FQ', 'CY', 'CQ'

STOCK_CODE_DESC = '股票代碼 (e.g. AAPL, TSLA, MSFT:NasdaqGS)'
CURRENCY_DESC = '幣別代碼 (e.g. USD, TWD, JPY)'


@router.get(
    '/financials/{stock_code}/indicator-signals',
    summary='指標信號 (Indicator Signals)',
    response_model=AppResponse,
)
async def get_indicator_signals(
    stock_code: str = Path(..., description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=16, description='指定回傳欄位 (必填，最多16個)。例如: fcf_positive_years_7y, zero_growth_buy_point'),
    currency: str = Query('USD', description=CURRENCY_DESC),
):
    """
    **取得指標信號數據 (Scalar)**

    計算各種排名與新高低信號指標，回傳單筆結果。所有值為整數或布林。

    ### 📝 自由現金流
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `fcf_positive_years_7y` | 近7年FCF為正的年數 | 0~7 |
    | `fcf_negative_years_7y` | 近7年FCF為負的年數 | 0~7 |

    ### 📝 稅後淨利 新高/新低
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `profit_n_quarter_high` | 季稅後淨利連續N季新高 | 整數 |
    | `profit_n_quarter_low` | 季稅後淨利連續N季新低 | 整數 |
    | `profit_n_year_high` | 年稅後淨利連續N年新高 | 整數 |
    | `profit_n_year_low` | 年稅後淨利連續N年新低 | 整數 |

    ### 📝 月/年營收 新高/新低
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `revenue_n_month_high` | 月營收連續N月新高 | 整數 |
    | `revenue_n_month_low` | 月營收連續N月新低 | 整數 |
    | `revenue_n_year_high` | 年營收連續N年新高 | 整數 |
    | `revenue_n_year_low` | 年營收連續N年新低 | 整數 |

    ### 📝 排名/記錄
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `revenue_ranking_n_month` | 最新月營收在歷史(2004起)中的排名 | 整數 |
    | `record_high_monthly_rev` | 最新月營收是否為歷史新高 | true/false |

    ### 📝 零成長買賣點 (StockSardine)
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `zero_growth_buy_point` | 零成長買點 (預設) | 倍數 4.0~15.0 (0.5步進) |
    | `zero_growth_sell_point` | 零成長賣點 (預設) | 倍數 1.0~7.0 (0.5步進) |
    """
    return await sp_signals_service.get_indicator_signals(
        stock_code, metrics, currency
    )


@router.get(
    '/financials/{stock_code}/rating-signals',
    summary='評分信號 (Rating Signals)',
    response_model=AppResponse,
)
async def get_rating_signals(
    stock_code: str = Path(..., description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=17, description='指定回傳欄位 (必填，最多17個)。例如: rating_growth, rating_roe, lynch_st_growth_momentum'),
    currency: str = Query('USD', description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.CQ, description='期間類型：CQ (日曆季) / CY (日曆年)'),
    period_count: int = Query(40, ge=1, le=40, description='期間數量 (1~40)'),
):
    """
    **取得評分信號數據 (季度時序)**

    StockSardine Rating 評分系統 + NumberOfGrowth_Ext，每季一筆。
    用於與 PHP `StockSardine_Rating_*` 指標對齊。

    ### 📝 StockSardine Rating 底層評分
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `rating_growth_op_margin` | 營業利益率評分 (近4Q全正→8) | 0 或 8 |
    | `rating_growth` | 營業利益成長率評分 | 0/10/12/15 |
    | `rating_roe` | ROE 評分 | 0/20/24/32 |
    | `rating_ocf` | 營業現金流評分 (TTM>0→10) | 0 或 10 |
    | `rating_icr` | 利息保障倍數評分 | 0/6/9/12 |
    | `rating_op_pct` | 本業獲利比重評分 | 0/15/18 |
    | `rating_payout` | 配息率評分 (≥50%→5) | 0 或 5 |

    ### 📝 StockSardine Rating Combo 組合評分
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `rating_growth_combo` | 成長組合 (Growth score) | 0~15 |
    | `rating_profitability_combo` | 獲利組合 (OPMargin+ROE) | 0~40 |
    | `rating_cashflow_combo` | 現金流組合 (OCF score) | 0~10 |
    | `rating_quality_combo` | 品質組合 (ICR+OP%+Payout) | 0~35 |

    ### 📝 成長年數
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `num_growth_ext` | 近4年淨利正成長次數 | 0~4 |

    ### 📝 Lynch 評分
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `lynch_st_growth_momentum` | 近4季淨利YoY成長次數 × 5 | 0/5/10/15/20 |
    | `lynch_market_prospect` | 本季PE vs 去年同季PE (目前回0) | 0/10 |
    | `lynch_lt_growth_momentum` | 近4年淨利YoY成長次數 × 5 | 0/5/10/15/20 |
    | `lynch_exdvd_return` | 除息報酬率評分 (需除息資料，目前回0) | 0~30 |
    | `lynch_competitiveness` | OM vs 產業中位數 (需跨公司資料，目前回0) | 0/20 |
    """
    return await sp_signals_service.get_rating_signals(
        stock_code, metrics, currency, period_type.value, period_count
    )
