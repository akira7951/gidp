from fastapi import APIRouter, Query, Depends
from typing import List, Optional, Literal
from datetime import date as _date, timedelta

from app.schemas.commonResponse import AppResponse
from app.adapters.tw_dynamodb import get_tw_dynamodb_client
from app.adapters.tw_dynamo_client import TwDynamoDBClient
from app.api.services import tw_indicator_service

STOCK_CODE_DESC = '股票代碼 (必填，最多10個)。例如: 2330, 2317'
CURRENCY_DESC = '幣別代碼 (e.g. TWD, USD, JPY)'
PERIOD_COUNT_DESC = '期間數量 (1~40)，例如 10 表示近 10 期'

_TODAY = _date.today()
_TODAY_STR = _TODAY.strftime('%Y-%m-%d')
_ONE_MONTH_AGO_STR = (_TODAY - timedelta(days=30)).strftime('%Y-%m-%d')

router = APIRouter()


# ─────────────────────────────────
# Daily
# ─────────────────────────────────

@router.get('/tw/daily', summary='台股日頻指標查詢', response_model=AppResponse, responses={
    200: {
        'description': 'Daily indicator data retrieved successfully',
        'content': {
            'application/json': {
                'example': {
                    'success': True,
                    'message': 'Found 2 records for 2330, 2317 (daily)',
                    'elapsed_seconds': 0.152,
                    'data': [
                        {
                            'identifier': '2330',
                            'date': '2026-04-01',
                            'close': '895',
                            'volume': '25036'
                        },
                        {
                            'identifier': '2317',
                            'date': '2026-04-01',
                            'close': '116',
                            'volume': '18500'
                        }
                    ]
                }
            }
        }
    }
})
async def get_daily(
    stock_code: List[str] = Query(..., min_items=1, max_items=10, description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=10, description='指定回傳欄位 (必填，最多10個)。例如: close, volume'),
    start_date: Optional[str] = Query(None, example=_ONE_MONTH_AGO_STR, pattern=r'^\d{4}-\d{2}-\d{2}$', description='開始日期 (YYYY-MM-DD)，預設近 1 個月'),
    end_date: Optional[str] = Query(None, example=_TODAY_STR, pattern=r'^\d{4}-\d{2}-\d{2}$', description='結束日期 (YYYY-MM-DD)，預設今天'),
    period_count: Optional[int] = Query(None, ge=1, le=40, description=PERIOD_COUNT_DESC),
    currency: str = Query('TWD', description=CURRENCY_DESC),
    frequency: Literal['DAILY', 'WEEKLY', 'MONTHLY', 'QUARTERLY', 'YEARLY'] = Query('DAILY', description='資料頻率'),
    db: TwDynamoDBClient = Depends(get_tw_dynamodb_client)
):
    """
    **取得台股日頻指標資料**

    - **metrics** 為必填，單次最多 **10** 個指標
    - **start_date / end_date**: 選填，預設近 1 個月
    - **period_count**: 選填，限制每檔股票回傳筆數（近 N 期）
    - **currency**: 幣值轉換（預設 TWD，僅數值欄位會轉換）
    - **frequency**: 資料頻率（DAILY / WEEKLY / MONTHLY / QUARTERLY / YEARLY）

    ### 📝 支援 Metrics 列表（部分常用，共 240 個）
    | 代碼 | 說明 |
    | :--- | :--- |
    | `close` | 收盤價 |
    | `open` | 開盤價 |
    | `high` | 最高價 |
    | `low` | 最低價 |
    | `volume` | 成交量 |
    | `trading_value` | 成交金額 |
    | `transactions` | 成交筆數 |
    | `price_change` | 漲跌 |
    | `price_change_pct` | 漲跌幅 |
    | `adjusted_price_stock_daily` | 調整後股價 |
    | `shares_outstanding` | 在外流通股數 |
    | `qfii_trading_netshares_total` | 外資買賣超(合計) |
    | `big3_trading_netshares` | 三大法人買賣超 |
    | `proprietary_trading_netshares_total` | 自營商買賣超(合計) |
    | `margin_balance_margin_buy` | 融資買進 |
    """
    today = _date.today()
    if not end_date:
        end_date = today.strftime('%Y-%m-%d')
    if not start_date:
        start_date = (today - timedelta(days=30)).strftime('%Y-%m-%d')
    return await tw_indicator_service.query_daily(stock_code, start_date, end_date, metrics, currency, frequency, db, period_count)


# ─────────────────────────────────
# Monthly
# ─────────────────────────────────

@router.get('/tw/monthly', summary='台股月頻指標查詢', response_model=AppResponse, responses={
    200: {
        'description': 'Monthly indicator data retrieved successfully',
        'content': {
            'application/json': {
                'example': {
                    'success': True,
                    'message': 'Found 2 records for 2330, 2317 (monthly)',
                    'elapsed_seconds': 0.134,
                    'data': [
                        {
                            'identifier': '2330',
                            'month': '2026-01',
                            'latest_revenue_monthly_current_ytd': '268840000'
                        },
                        {
                            'identifier': '2317',
                            'month': '2026-01',
                            'latest_revenue_monthly_current_ytd': '459320000'
                        }
                    ]
                }
            }
        }
    }
})
async def get_monthly(
    stock_code: List[str] = Query(..., min_items=1, max_items=10, description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=10, description='指定回傳欄位 (必填，最多10個)。例如: monthly_revenue, latest_revenue_monthly_yo_y_percent'),
    start_month: Optional[str] = Query(None, example='2026-01', pattern=r'^\d{4}-\d{2}$', description='起始月份 (YYYY-MM)，選填'),
    end_month: Optional[str] = Query(None, example='2026-03', pattern=r'^\d{4}-\d{2}$', description='結束月份 (YYYY-MM)，選填'),
    period_count: int = Query(10, ge=1, le=40, description=PERIOD_COUNT_DESC),
    currency: str = Query('TWD', description=CURRENCY_DESC),
    frequency: Literal['MONTHLY', 'QUARTERLY', 'YEARLY'] = Query('MONTHLY', description='資料頻率'),
    db: TwDynamoDBClient = Depends(get_tw_dynamodb_client)
):
    """
    **取得台股月頻指標資料**

    - **metrics** 為必填，單次最多 **10** 個指標
    - **start_month / end_month**: 選填，未填則依 **period_count** 回傳近 N 期
    - **period_count**: 每檔股票回傳筆數（預設 10）
    - **currency**: 幣值轉換（預設 TWD，僅數值欄位會轉換）
    - **frequency**: 資料頻率（MONTHLY / QUARTERLY / YEARLY）

    ### 📝 支援 Metrics 列表（共 22 個）
    | 代碼 | 說明 |
    | :--- | :--- |
    | `monthly_revenue` | 月營收 |
    | `latest_revenue_monthly_current_ytd` | 當月營收累計 |
    | `latest_revenue_monthly_last_month` | 上月營收 |
    | `latest_revenue_monthly_last_year` | 去年同月營收 |
    | `latest_revenue_monthly_last_ytd` | 去年同期累計 |
    | `latest_revenue_monthly_mo_m_percent` | 月營收月增率 |
    | `latest_revenue_monthly_yo_y_percent` | 月營收年增率 |
    | `latest_revenue_monthly_ytdyoy_percent` | YTD 年增率 |
    """
    today = _date.today()
    if not end_month:
        end_month = today.strftime('%Y-%m')
    if not start_month:
        start_month = '2015-01'
    return await tw_indicator_service.query_monthly(stock_code, start_month, end_month, metrics, currency, frequency, db, period_count)


# ─────────────────────────────────
# Quarterly
# ─────────────────────────────────

@router.get('/tw/quarterly', summary='台股季頻指標查詢', response_model=AppResponse, responses={
    200: {
        'description': 'Quarterly indicator data retrieved successfully',
        'content': {
            'application/json': {
                'example': {
                    'success': True,
                    'message': 'Found 2 records for 2330, 2317 (quarterly)',
                    'elapsed_seconds': 0.145,
                    'data': [
                        {
                            'identifier': '2330',
                            'calendar_year': '2024',
                            'calendar_quarter': 'Q1',
                            'accounts_receivable_net': '279051553000',
                            'additional_paidin_capital': '35234807000'
                        },
                        {
                            'identifier': '2317',
                            'calendar_year': '2024',
                            'calendar_quarter': 'Q1',
                            'accounts_receivable_net': '186730000000',
                            'additional_paidin_capital': '31244000000'
                        }
                    ]
                }
            }
        }
    }
})
async def get_quarterly(
    stock_code: List[str] = Query(..., min_items=1, max_items=10, description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=10, description='指定回傳欄位 (必填，最多10個)。例如: total_revenue, net_income'),
    start_year: Optional[int] = Query(None, example=2020, ge=2010, le=2100, description='起始年份，選填'),
    end_year: Optional[int] = Query(None, example=2025, ge=2010, le=2100, description='結束年份，選填'),
    period_count: int = Query(10, ge=1, le=40, description=PERIOD_COUNT_DESC),
    currency: str = Query('TWD', description=CURRENCY_DESC),
    frequency: Literal['QUARTERLY', 'YEARLY'] = Query('QUARTERLY', description='資料頻率'),
    db: TwDynamoDBClient = Depends(get_tw_dynamodb_client)
):
    """
    **取得台股季頻指標資料**

    - **metrics** 為必填，單次最多 **10** 個指標
    - **start_year / end_year**: 選填，未填則依 **period_count** 回傳近 N 期
    - **period_count**: 每檔股票回傳筆數（預設 10）
    - **currency**: 幣值轉換（預設 TWD，僅數值欄位會轉換）
    - **frequency**: 資料頻率（QUARTERLY / YEARLY）

    ### 📝 YEARLY 年度加總規則
    - 單季值欄位（如 Revenue, NetIncome）：四季加總
    - 累計值欄位（如 Assets, Liabilities 等時點值）：取 Q4 值
    - 僅回傳已結束的完整年度

    ### 📝 支援 Metrics 列表（部分常用，共 2,170 個）
    | 代碼 | 說明 |
    | :--- | :--- |
    | `total_revenue` | 營業收入 |
    | `total_operation_revenue` | 營業收入合計 |
    | `net_income` | 淨利 |
    | `operating_income` | 營業利益 |
    | `gross_profit` | 毛利 |
    | `basic_eps` | 基本每股盈餘 |
    | `diluted_eps` | 稀釋每股盈餘 |
    | `total_assets` | 資產總額 |
    | `total_current_assets` | 流動資產 |
    | `total_liabilities` | 負債總額 |
    | `total_current_liab` | 流動負債 |
    | `total_equity` | 股東權益 |
    | `cash_equiv` | 現金及約當現金 |
    | `accounts_receivable_net` | 應收帳款 |
    | `additional_paidin_capital` | 資本公積 |
    """
    today = _date.today()
    if not end_year:
        end_year = today.year
    if not start_year:
        start_year = 2015
    return await tw_indicator_service.query_quarterly(stock_code, start_year, end_year, metrics, currency, frequency, db, period_count)


# ─────────────────────────────────
# Yearly
# ─────────────────────────────────

@router.get('/tw/yearly', summary='台股年頻指標查詢', response_model=AppResponse, responses={
    200: {
        'description': 'Yearly indicator data retrieved successfully',
        'content': {
            'application/json': {
                'example': {
                    'success': True,
                    'message': 'Found 2 records for 2330, 2317 (yearly)',
                    'elapsed_seconds': 0.128,
                    'data': [
                        {
                            'identifier': '2330',
                            'calendar_year': '2024',
                            'shareholders_meeting_date': '20240604',
                            'shareholders_relationship_befor_annual_report': '113年年報前'
                        },
                        {
                            'identifier': '2317',
                            'calendar_year': '2024',
                            'shareholders_meeting_date': '20240618',
                            'shareholders_relationship_befor_annual_report': '113年年報前'
                        }
                    ]
                }
            }
        }
    }
})
async def get_yearly(
    stock_code: List[str] = Query(..., min_items=1, max_items=10, description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=10, description='指定回傳欄位 (必填，最多10個)。例如: shareholders_meeting_date, shareholders_relationship_befor_annual_report'),
    start_year: Optional[int] = Query(None, example=2020, ge=2010, le=2100, description='起始年份，選填'),
    end_year: Optional[int] = Query(None, example=2025, ge=2010, le=2100, description='結束年份，選填'),
    period_count: int = Query(10, ge=1, le=40, description=PERIOD_COUNT_DESC),
    currency: str = Query('TWD', description=CURRENCY_DESC),
    db: TwDynamoDBClient = Depends(get_tw_dynamodb_client)
):
    """
    **取得台股年頻指標資料**

    - **metrics** 為必填，單次最多 **10** 個指標
    - **start_year / end_year**: 選填，未填則依 **period_count** 回傳近 N 期
    - **period_count**: 每檔股票回傳筆數（預設 10）
    - **currency**: 幣值轉換（預設 TWD，僅數值欄位會轉換）

    ### 📝 支援 Metrics 列表（共 18 個）
    | 代碼 | 說明 |
    | :--- | :--- |
    | `shareholders_meeting_date` | 股東會日期 |
    | `shareholders_relationship_befor_annual_report` | 股東關係(年報前) |
    """
    today = _date.today()
    if not end_year:
        end_year = today.year
    if not start_year:
        start_year = 2010
    return await tw_indicator_service.query_yearly(stock_code, start_year, end_year, metrics, currency, db, period_count)


# ─────────────────────────────────
# Info
# ─────────────────────────────────

@router.get('/tw/info', summary='台股基本資料查詢', response_model=AppResponse, responses={
    200: {
        'description': 'Stock info retrieved successfully',
        'content': {
            'application/json': {
                'example': {
                    'success': True,
                    'message': 'Found 2 records for 2330, 2317 (info)',
                    'elapsed_seconds': 0.089,
                    'data': [
                        {
                            'identifier': '2330',
                            'main_business_operation': '依客戶之訂單與其提供之產品...'
                        },
                        {
                            'identifier': '2317',
                            'main_business_operation': '精密電氣連接器...'
                        }
                    ]
                }
            }
        }
    }
})
async def get_info(
    stock_code: List[str] = Query(..., min_items=1, max_items=10, description=STOCK_CODE_DESC),
    metrics: List[str] = Query(default=None, description='指定回傳欄位（選填，不填回傳全部）。例如: main_business_operation, chairman'),
    db: TwDynamoDBClient = Depends(get_tw_dynamodb_client)
):
    """
    **取得台股基本資料**

    - 每檔股票僅一筆資料，包含主要業務、董事長等靜態欄位
    - **metrics**: 篩選指定欄位（選填，不填回傳全部）

    ### 📝 支援 Metrics 列表（共 32 個）
    | 代碼 | 說明 |
    | :--- | :--- |
    | `company_name_chinese` | 公司名稱(中文) |
    | `company_short_name_chinese` | 公司簡稱(中文) |
    | `company_code` | 公司代碼 |
    | `chairman` | 董事長 |
    | `ceo` | 總經理 |
    | `speaker` | 發言人 |
    | `main_business_operation` | 主要業務 |
    | `sector` | 產業類別 |
    | `date_of_incorporation` | 成立日期 |
    | `date_of_listing` | 上市日期 |
    | `paid_up_capital` | 實收資本額 |
    | `auditor` | 簽證會計師事務所 |
    | `company_website` | 公司網站 |
    """
    return await tw_indicator_service.query_info(stock_code, metrics, db)
