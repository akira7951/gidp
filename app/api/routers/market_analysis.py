from fastapi import APIRouter, Query, Path
from typing import List, Literal
from datetime import date as _date, datetime as _dt, timedelta

from app.api.services import market_valuation_service, market_technical_service
from app.schemas.commonResponse import AppResponse

router = APIRouter()

STOCK_CODE_DESC = '股票代碼 (e.g. AAPL, TSLA, MSFT:NasdaqGS)'
CURRENCY_DESC = '幣別代碼 (e.g. USD, TWD, JPY)'
DATE_DESC = '日期格式 (MM/DD/YYYY, e.g. 01/01/2023)'
_END_DATE_DEFAULT = f'12/31/{_date.today().year}'

@router.get(
    '/market/{stock_code}/extended-valuation',
    summary='延伸估值分析 (Extended Valuation)',
    response_model=AppResponse,
)
async def get_extended_valuation(
    stock_code: str = Path(..., description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=10, description='指定回傳欄位 (必填，最多10個)。例如: pe_trailing_4q, pb_current_q'),
    currency: str = Query('USD', description=CURRENCY_DESC),
    start_date: str = Query('01/01/2025', description=f'開始日期 {DATE_DESC}'),
    end_date: str = Query(_END_DATE_DEFAULT, description=f'結束日期 {DATE_DESC}'),
    frequency: Literal['DAILY', 'MONTHLY'] = Query('MONTHLY', description='輸出頻率 (DAILY=每日 / MONTHLY=月底取樣)'),
):
    """
    **取得延伸估值分析數據**

    使用日股價 + 季度財報計算估值指標。透過 `frequency` 參數控制輸出頻率。

    ### 📝 頻率說明
    | 頻率 | 說明 |
    | :--- | :--- |
    | `MONTHLY` (預設) | 月底取樣，支援全部指標 (PE/PB/河流圖/PSR/BV/EPS) |
    | `DAILY` | 每日一筆，僅支援 `pe_trailing_4q` 和 `pb_current_q` |

    ### 📝 PE / PB (DAILY + MONTHLY)
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `pe_trailing_4q` | 本益比 (Trailing 4Q) | 調整後收盤價 / NormalizedEPS_TTM |
    | `pb_current_q` | 股價淨值比 (Current Q) | 調整後收盤價 / 每股淨值 |

    ### 📝 PE 河流圖 (MONTHLY only)
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `pe_trailing_4q_avg` | PE 均值 (3年Trimmean) | 近3年每日PE去極端20%後均值 |
    | `pe_trailing_4q_1std` | PE 均值−1σ | avg − 母體標準差 |
    | `pb_avg` | PB 均值 (PB 河流圖) | 近10年所有日 PB 的平均值 |

    ### 📝 估值延伸 (MONTHLY only)
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `book_value_month` | 每股淨值 (月) | Close / PB (逐月月底取樣) |
    | `psr_month` | 股價營收比 (月) | Close / (Revenue_TTM / Shares) |
    | `eps_month` | 隱含月EPS | 月底Close / PE，fallback BasicEPS_TTM |
    """
    return await market_valuation_service.get_extended_valuation(
        stock_code, metrics, currency, start_date, end_date, frequency
    )


# ── Technical Indicators (從 S&P 日股價計算 SMA/EMA/MACD/KD/StockTed 等) ──

_tech_default_end = _END_DATE_DEFAULT
_tech_default_start = f'01/01/{_date.today().year - 2}'

@router.get(
    '/market/{stock_code}/technical-indicators',
    summary='技術指標 (Technical Indicators)',
    response_model=AppResponse,
)
async def get_technical_indicators(
    stock_code: str = Path(..., description=STOCK_CODE_DESC),
    metrics: List[str] = Query(
        ..., min_items=1, max_items=30,
        description='指定回傳欄位 (必填，最多30個)。例如: sma_20d, ema_20d, dif_12_26, kvalue_9d, tu_line',
    ),
    currency: str = Query('USD', description=CURRENCY_DESC),
    start_date: str = Query(_tech_default_start, description='開始日期 (MM/DD/YYYY)，預設 2 年前'),
    end_date: str = Query(_tech_default_end, description='結束日期 (MM/DD/YYYY)，預設今天'),
):
    """
    **取得技術指標數據 (日頻率)**

    系統自動從 S&P 取得每日收盤價、最高價、最低價、成交量等數據，計算各類技術指標。
    為支援 SMA/EMA 計算，系統會在指定 start_date 之前額外取得約 400 天歷史數據作為初始化窗口。

    ### 📝 移動平均線 (SMA)
    | 代碼 | 說明 |
    | :--- | :--- |
    | `sma_5d` ~ `sma_240d` | 5/10/20/60/120/240 日均線 |

    ### 📝 指數移動平均 (EMA)
    | 代碼 | 說明 |
    | :--- | :--- |
    | `ema_5d` ~ `ema_240d` | 5/10/20/60/120/240 日 EMA |

    ### 📝 價格 / MACD / KD / StockTed / BIAS
    | 代碼 | 說明 |
    | :--- | :--- |
    | `daily_price_change` / `daily_price_change_pct` | 日漲跌 |
    | `avg_trading_price` | 日均交易價 |
    | `bias_60d` | 60日乖離率 |
    | `dif_12_26` / `dif_sma_9d` / `dem_9` / `macd_histogram` | MACD 系列 |
    | `rsv` / `kvalue_9d` / `dvalue_9d` | KD 系列 |
    | `tu_line` / `td_line` / `tm_line` / `wd_line` / `md_line` | StockTed 系列 |

    > 💡 完整技術指標 docstring 請參考 Swagger UI
    """
    return await market_technical_service.get_technical_indicators(
        stock_code, metrics, currency, start_date, end_date
    )
