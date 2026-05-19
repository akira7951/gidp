from fastapi import APIRouter, Query, Depends
from typing import List, Optional
from datetime import date as _date, timedelta

from app.schemas.commonResponse import AppResponse
from app.adapters.tw_dynamodb import get_tw_dynamodb_client
from app.adapters.tw_dynamo_client import TwDynamoDBClient
from app.api.services import tw_indicator_service

STOCK_CODE_DESC = '股票代碼 (必填，最多10個)。例如: 2330, 2317'
PERIOD_COUNT_DESC = '期間數量 (1~40)，例如 10 表示近 10 期'

_TODAY = _date.today()
_TODAY_STR = _TODAY.strftime('%Y-%m-%d')
_ONE_MONTH_AGO_STR = (_TODAY - timedelta(days=30)).strftime('%Y-%m-%d')

router = APIRouter()


# ─────────────────────────────────
# Composite Daily
# ─────────────────────────────────

@router.get('/tw/composite/daily', summary='台股日頻複合型指標查詢', response_model=AppResponse, responses={
    200: {
        'description': 'Composite daily indicator data retrieved successfully',
        'content': {
            'application/json': {
                'example': {
                    'success': True,
                    'message': 'Found 2 records for 2330, 2317 (holding_statistics, significant_news)',
                    'elapsed_seconds': 0.132,
                    'data': [
                        {
                            'identifier': '2330',
                            'date': '2026-04-24',
                            'holding_statistics': [
                                {
                                    'category': '1',
                                    'numbers': '1964085',
                                    'shares': '239156109',
                                    'percentage': '0.92'
                                }
                            ],
                            'significant_news': [
                                {
                                    'date': '2026-04-25',
                                    'time': '18:30:00',
                                    'summary': '公告本公司董事會決議...',
                                    'details': '主旨：...'
                                }
                            ]
                        },
                        {
                            'identifier': '2317',
                            'date': '2026-04-24',
                            'holding_statistics': [
                                {
                                    'category': '1',
                                    'numbers': '523000',
                                    'shares': '98500000',
                                    'percentage': '0.71'
                                }
                            ],
                            'significant_news': [
                                {
                                    'date': '2026-04-25',
                                    'time': '16:00:00',
                                    'summary': '公告本公司董事會決議...',
                                    'details': '主旨：...'
                                }
                            ]
                        }
                    ]
                }
            }
        }
    }
})
async def get_composite_daily(
    stock_code: List[str] = Query(..., min_items=1, max_items=10, description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=10, description='指定複合型指標 (必填，最多10個)。例如: insider_holdings, holding_by_institution'),
    start_date: Optional[str] = Query(None, example=_ONE_MONTH_AGO_STR, pattern=r'^\d{4}-\d{2}-\d{2}$', description='開始日期 (YYYY-MM-DD)，預設近 1 個月'),
    end_date: Optional[str] = Query(None, example=_TODAY_STR, pattern=r'^\d{4}-\d{2}-\d{2}$', description='結束日期 (YYYY-MM-DD)，預設今天'),
    period_count: Optional[int] = Query(None, ge=1, le=40, description=PERIOD_COUNT_DESC),
    db: TwDynamoDBClient = Depends(get_tw_dynamodb_client)
):
    """
    **取得台股日頻複合型指標資料（List of Maps）**

    - **metrics** 為必填，單次最多 **10** 個指標
    - **start_date / end_date**: 選填，預設近 1 個月
    - **period_count**: 選填，限制每檔股票回傳筆數（近 N 期）
    - 回傳值為 List of Maps 結構，與單一數值指標（`/api/tw/daily`）不同

    ### 📝 支援 Metrics 列表
    | 代碼 | 說明 |
    | :--- | :--- |
    | `dividend_transfers` | 股權轉讓記錄 |
    | `insider_holdings` | 內部人持股 |
    | `public_notices` | 公告資訊 |
    | `holding_by_level` | 持股分級 |
    | `significant_news` | 重大訊息 |
    | `holding_statistics` | 集保統計 |
    | `holding_by_institution` | 法人持股 |
    """
    today = _date.today()
    if not end_date:
        end_date = today.strftime('%Y-%m-%d')
    if not start_date:
        start_date = (today - timedelta(days=30)).strftime('%Y-%m-%d')
    return await tw_indicator_service.query_composite_daily(stock_code, start_date, end_date, metrics, db, period_count)


# ─────────────────────────────────
# Composite Quarterly
# ─────────────────────────────────

@router.get('/tw/composite/quarterly', summary='台股季頻複合型指標查詢', response_model=AppResponse, responses={
    200: {
        'description': 'Composite quarterly indicator data retrieved successfully',
        'content': {
            'application/json': {
                'example': {
                    'success': True,
                    'message': 'Found 2 records for 2330, 2317 (china_investments)',
                    'elapsed_seconds': 0.145,
                    'data': [
                        {
                            'identifier': '2330',
                            'calendar_year': '2025',
                            'calendar_quarter': 'Q3',
                            'china_investments': [
                                {
                                    'investee': '台積電中國子公司',
                                    'shares_held_pct': '100.00',
                                    'paid_up_capital': '18939667',
                                    'book_value': '113776566',
                                    'operation': '積體電路及其他半導體裝置之製造、銷售、測試與電腦輔助設計'
                                }
                            ]
                        },
                        {
                            'identifier': '2317',
                            'calendar_year': '2025',
                            'calendar_quarter': 'Q3',
                            'china_investments': [
                                {
                                    'investee': '鴻海精密(中國)有限公司',
                                    'shares_held_pct': '100.00',
                                    'paid_up_capital': '5000000',
                                    'book_value': '8500000',
                                    'operation': '電子產品及零組件製造'
                                }
                            ]
                        }
                    ]
                }
            }
        }
    }
})
async def get_composite_quarterly(
    stock_code: List[str] = Query(..., min_items=1, max_items=10, description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=10, description='指定複合型指標 (必填，最多10個)。例如: china_investments, fund_holdings'),
    start_year: Optional[int] = Query(None, example=2020, ge=2010, le=2100, description='起始年份，選填'),
    end_year: Optional[int] = Query(None, example=2025, ge=2010, le=2100, description='結束年份，選填'),
    period_count: int = Query(10, ge=1, le=40, description=PERIOD_COUNT_DESC),
    db: TwDynamoDBClient = Depends(get_tw_dynamodb_client)
):
    """
    **取得台股季頻複合型指標資料（List of Maps）**

    - **metrics** 為必填，單次最多 **10** 個指標
    - **start_year / end_year**: 選填，未填則依 **period_count** 回傳近 N 期
    - **period_count**: 每檔股票回傳筆數（預設 10）

    ### 📝 支援 Metrics 列表
    | 代碼 | 說明 |
    | :--- | :--- |
    | `china_investments` | 大陸投資 |
    | `overseas_investments` | 海外投資 |
    | `financial_reports` | 財報文件 |
    | `fund_holdings` | 基金持股 |
    """
    today = _date.today()
    if not end_year:
        end_year = today.year
    if not start_year:
        start_year = 2015
    return await tw_indicator_service.query_composite_quarterly(stock_code, start_year, end_year, metrics, db, period_count)


# ─────────────────────────────────
# Composite Yearly
# ─────────────────────────────────

@router.get('/tw/composite/yearly', summary='台股年頻複合型指標查詢', response_model=AppResponse, responses={
    200: {
        'description': 'Composite yearly indicator data retrieved successfully',
        'content': {
            'application/json': {
                'example': {
                    'success': True,
                    'message': 'Found 2 records for 2330, 2317 (shareholder_meetings)',
                    'elapsed_seconds': 0.128,
                    'data': [
                        {
                            'identifier': '2330',
                            'calendar_year': '2025',
                            'shareholder_meetings': [
                                {
                                    'year': '2025',
                                    'nature': '常會',
                                    'data_type': '股東會相關資料',
                                    'detail': '開會通知',
                                    'file_link': 'https://doc.twse.com.tw/...',
                                    'closing_type': '',
                                    'memo': ''
                                }
                            ]
                        },
                        {
                            'identifier': '2317',
                            'calendar_year': '2025',
                            'shareholder_meetings': [
                                {
                                    'year': '2025',
                                    'nature': '常會',
                                    'data_type': '股東會相關資料',
                                    'detail': '議事手冊及會議補充資料',
                                    'file_link': 'https://doc.twse.com.tw/...',
                                    'closing_type': '',
                                    'memo': ''
                                }
                            ]
                        }
                    ]
                }
            }
        }
    }
})
async def get_composite_yearly(
    stock_code: List[str] = Query(..., min_items=1, max_items=10, description=STOCK_CODE_DESC),
    metrics: List[str] = Query(..., min_items=1, max_items=10, description='指定複合型指標 (必填，最多10個)。例如: shareholder_meetings'),
    start_year: Optional[int] = Query(None, example=2020, ge=2010, le=2100, description='起始年份，選填'),
    end_year: Optional[int] = Query(None, example=2025, ge=2010, le=2100, description='結束年份，選填'),
    period_count: int = Query(10, ge=1, le=40, description=PERIOD_COUNT_DESC),
    db: TwDynamoDBClient = Depends(get_tw_dynamodb_client)
):
    """
    **取得台股年頻複合型指標資料（List of Maps）**

    - **metrics** 為必填，單次最多 **10** 個指標
    - **start_year / end_year**: 選填，未填則依 **period_count** 回傳近 N 期
    - **period_count**: 每檔股票回傳筆數（預設 10）

    ### 📝 支援 Metrics 列表
    | 代碼 | 說明 |
    | :--- | :--- |
    | `shareholder_meetings` | 股東會文件 |
    """
    today = _date.today()
    if not end_year:
        end_year = today.year
    if not start_year:
        start_year = 2010
    return await tw_indicator_service.query_composite_yearly(stock_code, start_year, end_year, metrics, db, period_count)


# ─────────────────────────────────
# Composite Info
# ─────────────────────────────────

@router.get('/tw/composite/info', summary='台股基本資料複合型指標查詢', response_model=AppResponse, responses={
    200: {
        'description': 'Composite info retrieved successfully',
        'content': {
            'application/json': {
                'example': {
                    'success': True,
                    'message': 'Found 2 records for 2330, 2317 (industry_level)',
                    'elapsed_seconds': 0.089,
                    'data': [
                        {
                            'identifier': '2330',
                            'industry_level': [
                                {
                                    'name': '半導體',
                                    'level': 'D000',
                                    'detail': [
                                        {
                                            'name': 'IC/晶圓製造',
                                            'level': 'D300',
                                            'stream': '中游'
                                        }
                                    ]
                                }
                            ]
                        },
                        {
                            'identifier': '2317',
                            'industry_level': [
                                {
                                    'name': '通訊網路',
                                    'level': 'G000',
                                    'detail': [
                                        {
                                            'name': '通訊網路設備',
                                            'level': 'G200',
                                            'stream': '中游'
                                        }
                                    ]
                                }
                            ]
                        }
                    ]
                }
            }
        }
    }
})
async def get_composite_info(
    stock_code: List[str] = Query(..., min_items=1, max_items=10, description=STOCK_CODE_DESC),
    metrics: List[str] = Query(default=None, description='指定複合型指標（選填，不填回傳全部）。例如: industry_level'),
    db: TwDynamoDBClient = Depends(get_tw_dynamodb_client)
):
    """
    **取得台股基本資料複合型指標（巢狀 Map）**

    - 每檔股票僅一筆資料
    - **metrics**: 篩選指定欄位（選填，不填回傳全部複合型欄位）

    ### 📝 支援 Metrics 列表
    | 代碼 | 說明 |
    | :--- | :--- |
    | `industry_level` | 產業分類 |
    """
    return await tw_indicator_service.query_composite_info(stock_code, metrics, db)
