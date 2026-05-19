import time
import json
from fastapi import HTTPException,status
from typing import Dict,Any
from datetime import datetime
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models.stock_tw import StockTW
from app.api.services.sp_financials_service import get_dividend_policy
from app.utils.redis_helper import RedisHelper

# 描述文字
_DVD_TITLE = '現金股息'
_DVD_DESC = '現金股息指的是公司每年直接發放給股東的現金獲利分配，反映企業盈餘是否穩定、願意回饋股東。'
_YIELD_TITLE = '現金股息殖利率'
_YIELD_DESC = '現金股息殖利率是將每年發放的現金股息金額除以當年度股價，公式為： 殖利率 = 現金股息 ÷ 股價。它衡量投資人每投入1元資金所能獲得的現金報酬率，殖利率越高，表示現金回報越豐厚。'

# Redis 快取設定
_CACHE_ENABLED = False
_CACHE_PREFIX = 'pro:dvd_yield'
_CACHE_TTL = 3600 # cache時間 1 小時

def _to_f(v)->float:
    if v is None: return 0.0
    try: return float(v)
    except (ValueError,TypeError): return 0.0

async def _get_stock_name(stock_code: str)->str:
    """從 stock_tw 表查詢公司名稱"""
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(StockTW.stock_name).where(StockTW.stock_code == stock_code)
        )
        name = result.scalar_one_or_none()
        return name or ''

async def get_dividend_vs_yield(stock_code: str,country: str = 'TW')->Dict[str,Any]:
    """
    現金股息 VS 殖利率
    - 使用 get_dividend_policy 取得現金股息 (dividend_per_share) 與年底收盤價
    - 計算殖利率 = 現金股息 ÷ 年底股價 × 100，年份 +1 (配息年度)
    - 回傳格式供前端圖表直接使用
    - Redis 快取 24 小時
    """
    start_time = time.perf_counter()

    # 檢查 Redis 快取
    cache_key = f'{_CACHE_PREFIX}:{stock_code}:{country}'
    if _CACHE_ENABLED:
        cached = await RedisHelper.get(cache_key)
        if cached:
            result = json.loads(cached)
            result['response_time'] = round(time.perf_counter()-start_time,4)
            result['state'] = 'cached'
            return result

    # 識別碼 & 幣別
    if country == 'TW':
        identifier = f'{stock_code}:TWSE'
        currency = 'TWD'
        unit_ref = '(元)'
    else:
        identifier = stock_code  # 美股格式已含交易所, e.g. MSFT:NasdaqGS
        currency = 'USD'
        unit_ref = '(USD)'

    start_date = '01/01/1990'
    end_date = datetime.now().strftime('%m/%d/%Y')

    # 取得股息與年底收盤價 (get_dividend_policy)
    dividend_result = await get_dividend_policy(
        stock_code=identifier,
        metrics=['dividend_per_share','daily_close_year'],
        currency=currency,
        start_date=start_date,
        end_date=end_date
    )

    rows = dividend_result.get('data',[])
    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND,detail='No dividend data found')

    # 查詢公司名稱 (台股)
    stock_name = ''
    if country == 'TW':
        stock_name = await _get_stock_name(stock_code)

    # 先建立年度 → 股息 / 年底收盤價 對照表
    div_map: Dict[str,float] = {}
    close_map: Dict[str,float] = {}

    for row in rows:
        date_str = row.get('date','')
        if not date_str:
            continue
        year = date_str[:4]
        div_map[year] = _to_f(row.get('dividend_per_share'))
        close_map[year] = _to_f(row.get('daily_close_year'))

    # 現金股息: 排除當年度未結算 (dividend=0 且為最後一年)
    sorted_years = sorted(div_map.keys())
    current_year = str(datetime.now().year)
    dividend_data: Dict[str,Any] = {}
    for y in sorted_years:
        dv = div_map[y]
        if y == current_year and dv == 0:
            continue  # 跳過當年度未結算
        dividend_data[y] = round(dv,2) if dv else 0

    # 殖利率: yield(Y) = dividend(Y-1) / close(Y) × 100
    # 用「配息發放年的年底股價」計算
    yield_data: Dict[str,Any] = {}
    for y in sorted_years:
        prev_year = str(int(y)-1)
        prev_div = div_map.get(prev_year)
        close_val = close_map.get(y,0)

        if prev_div is None:
            continue  # 前一年無股息資料，不產生殖利率
        if prev_div > 0 and close_val > 0:
            yield_data[y] = round(prev_div/close_val*100,1)
        else:
            yield_data[y] = ''

    result = {
        'status': 'OK',
        'state': 'new',
        'data': {
            'data': {
                'ua50001_cp': {
                    'ChineseAccount': _DVD_TITLE,
                    'Style': 'column',
                    'Links': [],
                    'Order': 1,
                    'EnglishAccount': 'TotalCashDividend_AGM_2020Revised',
                    'UnitRef': unit_ref,
                    'Explanation': _DVD_DESC,
                    'Data': dividend_data
                },
                'ua50022_cp': {
                    'ChineseAccount': _YIELD_TITLE,
                    'Style': 'line',
                    'Links': [],
                    'Order': 2,
                    'EnglishAccount': 'CashDVDYield_byYear',
                    'UnitRef': '%',
                    'Explanation': _YIELD_DESC,
                    'Data': yield_data
                }
            },
            'type': 'chart',
            'stock_code': stock_code,
            'stock_name': stock_name,
            'country': country
        },
        'response_time': round(time.perf_counter()-start_time,4)
    }

    # 寫入 Redis 快取 (24小時)
    if _CACHE_ENABLED:
        await RedisHelper.set(cache_key,json.dumps(result,ensure_ascii=False),ex=_CACHE_TTL)

    return result
