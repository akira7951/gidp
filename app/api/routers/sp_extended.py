from fastapi import APIRouter, Query, Path
from typing import List
from enum import Enum

from app.api.services import sp_extended_service
from app.schemas.commonResponse import AppResponse

router = APIRouter()

class PeriodType(str, Enum):
    FY, FQ, CY, CQ = 'FY', 'FQ', 'CY', 'CQ'

STOCK_CODE_DESC = '股票代碼 (e.g. AAPL, TSLA, MSFT:NasdaqGS)'
CURRENCY_DESC = '幣別代碼 (e.g. USD, TWD, JPY)'


@router.get(
    '/financials/{stock_code}/extended-financial',
    summary='延伸財報分析 (Extended Financial Analysis)',
    response_model=AppResponse,
)
async def get_extended_financial(
    stock_code: str = Path(..., description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=12, description='指定回傳欄位 (必填，最多12個)。例如: operating_earning_ttm, ev_to_ebitda'),
    currency: str = Query('USD', description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.FQ, description='期間類型：FY (會計年度) / FQ (會計季度) / CY (日曆年) / CQ (日曆季)'),
    period_count: int = Query(20, ge=1, le=100, description='期間數量 (1~100)'),
):
    """
    **取得延伸財報分析數據**

    提供衍生財報指標，包含 TTM、利息保障倍數、EV/EBITDA、年度+最新季 等計算。

    ### 📝 TTM / 營業利益
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `operating_earning_ttm` | 營業利益 TTM | 近4季 OperatingIncome 加總 |
    | `op_ttm_growth_history` | 營業利益 TTM 成長率 % | (近4Q OI合 / 去年全年OI - 1)×100 |

    ### 📝 利息保障倍數 / EBITDA
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `interest_coverage_rating` | 利息保障倍數(評等用) | PBT>0且利息=0→100000; 否則 EBIT/利息 |
    | `ebitda_op_per_share` | EBITDA(營業)每股 | (OI + D&A) / 衍生股數 × 10 |
    | `ev_to_ebitda` | 企業價值倍數 | (MarketCap + MVD) / EBITDA |

    ### 📝 配息率 / 淨利成長
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `payout_ratio_adj_q` | 最新有效配息率 | 取最近有效年度 PayoutRatio 值 |
    | `pl_parent_ttm_growth` | 歸母淨利 TTM 成長率 % | (近4Q NI合 / 去年NI - 1)×100 |

    ### 📝 年度+最新季
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `bvps_year_plus_latest_q` | 每股淨值(年+最新Q) | 年度BV為主; 無年度取最新季BV |
    | `eps_year_plus_latest_q` | EPS(年+最新Q) | 年度EPS為主; 無年度取近4Q加總 |
    | `profit_cont_yr_plus_lq` | 繼續營業利益(年+最新Q) | 年度NI; 無年度取近4Q加總 |
    """
    return await sp_extended_service.get_extended_financial(
        stock_code, metrics, currency, period_type.value, period_count
    )

@router.get(
    '/financials/{stock_code}/aggregate-balance-sheet',
    summary='彙總資產負債 (Aggregate Balance Sheet)',
    response_model=AppResponse,
)
async def get_aggregate_balance_sheet(
    stock_code: str = Path(..., description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=4, description='指定回傳欄位 (必填，最多4個)。例如: total_receivables_agg, total_payables_agg'),
    currency: str = Query('USD', description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.FQ, description='期間類型：FQ (會計季度) / FY (會計年度)'),
    period_count: int = Query(10, ge=1, le=40, description='期間數量 (1~40)'),
):
    """
    **取得彙總資產負債數據**

    提供應收帳款、應付帳款、長期金融投資、短期金融投資的彙總值。

    ### 📝 彙總指標
    | 代碼 | 說明 |
    | :--- | :--- |
    | `total_receivables_agg` | 應收帳款彙總 |
    | `total_payables_agg` | 應付帳款彙總 |
    | `lt_financial_invest_agg` | 長期金融投資彙總 |
    | `st_financial_invest_agg` | 短期金融投資彙總 |
    """
    return await sp_extended_service.get_aggregate_balance_sheet(
        stock_code, metrics, currency, period_type.value, period_count
    )

@router.get(
    '/financials/{stock_code}/advanced-ratios-ext',
    summary='進階財務比率延伸 (Advanced Ratios Extension)',
    response_model=AppResponse,
)
async def get_advanced_ratios_ext(
    stock_code: str = Path(..., description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=15, description='指定回傳欄位 (必填，最多15個)。例如: ncav_graham, depr_to_gp'),
    currency: str = Query('USD', description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.FY, description='期間類型：FY (會計年度) / FQ (會計季度)'),
    period_count: int = Query(10, ge=1, le=40, description='期間數量 (1~40)'),
):
    """
    **取得進階財務比率延伸指標數據**

    ### 📝 償債 / 財務結構
    | 代碼 | 說明 |
    | :--- | :--- |
    | `long_term_financial_debts` | 長期有息負債 (長期借款+公司債+一年內到期) |
    | `financial_debt_burden` | 有息負債合計 (長期+短期) |
    | `lt_debt_inc_dec` | 長期借款增減 (舉債+償還) |
    | `total_capital` | 總資本 (長期負債+權益) |
    | `return_on_total_capital` | 總資本報酬率 % |

    ### 📝 利潤補充
    | 代碼 | 說明 |
    | :--- | :--- |
    | `profit_loss_parent_combined` | 淨利 (母公司合併) |
    | `oper_profit_alt` | 營業利益 (替代) |
    | `gross_profit_operations` | 營業毛利 |
    | `ncav_graham` | Graham 每股淨流動資產 |
    | `current_ratio_yoy_ppt` | 流動比率 YoY 百分點變化 |

    ### 📝 折舊 / 利潤率 / 成本率
    | 代碼 | 說明 |
    | :--- | :--- |
    | `depr_to_gp` | 折舊佔毛利比 % |
    | `depr_to_rev` | 折舊佔營收比 % |
    | `ebitda_op_margin` | EBITDA(營業) Margin % |
    | `non_oper_to_rev` | 業外損益佔營收比 % |
    | `oper_cost_ratio` | 營業成本率 % |
    | `daily_close` | 期間收盤價 |
    """
    return await sp_extended_service.get_advanced_ext(
        stock_code, metrics, currency, period_type.value, period_count
    )

