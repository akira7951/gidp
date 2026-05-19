import asyncio
import time
import logging
import json
import calendar
from typing import List, Optional
from datetime import datetime, date, timedelta
from collections import defaultdict

from app.utils.api_errors import not_found_response, invalid_metrics_response

from app.adapters.tw_dynamo_client import TwDynamoDBClient
from app.utils.exchange_rate import ExchangeRate

logger = logging.getLogger(__name__)

# ─────────────────────────────────
# 常數
# ─────────────────────────────────

_BASE_CURRENCY = 'TWD'

TABLE_DAILY = 'tw_indicator_daily'
TABLE_MONTHLY = 'tw_indicator_monthly'
TABLE_QUARTERLY = 'tw_indicator_quarterly'
TABLE_YEARLY = 'tw_indicator_yearly'
TABLE_INFO = 'tw_indicator_info'

_STD_META_KEYS = {'identifier', 'date', 'month', 'calendar_year', 'calendar_quarter'}
_DDB_META_KEYS = {'pk', 'sk', '_xbrl_cumulative_fields', '_cumulative'}

# ─────────────────────────────────
# 數值轉換
# ─────────────────────────────────


def _to_numeric(v):
    """將 DynamoDB 值轉為數值型態（供內部運算使用），無法轉換則回傳 None"""
    if isinstance(v, (int, float)):
        return v
    if isinstance(v, str):
        try:
            f = float(v)
            return int(f) if f == int(f) else f
        except (ValueError, TypeError):
            return None
    return None


def _to_str(v):
    """
    將值轉為適當的輸出格式：
    - 數值 → 字串（與 sp_financials 回傳格式一致）
    - list / dict → 保留原型態
    - JSON 字串 → parse 成 list / dict
    - 其他 → 字串
    """
    if v is None:
        return None
    if isinstance(v, (list, dict)):
        return v
    num = _to_numeric(v)
    if num is not None:
        return str(num)
    if isinstance(v, str):
        stripped = v.strip()
        if (stripped.startswith('[') and stripped.endswith(']')) or \
           (stripped.startswith('{') and stripped.endswith('}')):
            try:
                return json.loads(stripped)
            except (json.JSONDecodeError, ValueError):
                pass
    return str(v)


def _convert_values(item: dict) -> dict:
    """將非 meta key 的值統一轉為適當的輸出格式"""
    converted = {}
    for k, v in item.items():
        if k in _STD_META_KEYS:
            converted[k] = v
        else:
            converted[k] = _to_str(v)
    return converted


# ─────────────────────────────────
# 幣值轉換
# ─────────────────────────────────


def _convert_currency(data, currency: str):
    """
    將數值欄位依匯率轉換。台股原始幣別為 TWD，
    若 currency == 'TWD' 則直接回傳不轉換。
    支援 list[dict] 或單筆 dict。
    """
    if currency == _BASE_CURRENCY:
        return data
    rate_info = ExchangeRate().get_realtime_rate(_BASE_CURRENCY, currency)
    rate = float(rate_info.get('exchange_rate', 1))
    if rate == 0:
        return data

    def _apply(item: dict) -> dict:
        converted = {}
        for k, v in item.items():
            if k in _STD_META_KEYS:
                converted[k] = v
                continue
            num = _to_numeric(v) if v is not None else None
            if num is not None:
                converted[k] = str(round(num * rate, 2))
            else:
                converted[k] = v
        return converted

    if isinstance(data, list):
        return [_apply(item) for item in data]
    if isinstance(data, dict):
        return _apply(data)
    return data


# ─────────────────────────────────
# #tifrs 記錄篩選
# ─────────────────────────────────


def _filter_tifrs_records(items: list, metrics: Optional[List[str]]) -> list:
    """
    過濾 sk 含 #tifrs 的記錄。
    - metrics 有指定時：檢查 #tifrs 記錄是否包含任一指定指標，無則濾掉
    - metrics 未指定時：預設濾掉 #tifrs 記錄
    """
    result = []
    for item in items:
        sk = item.get('sk', '')
        if '#' not in sk:
            result.append(item)
            continue
        if not metrics:
            continue
        item_fields = set(item.keys()) - _DDB_META_KEYS
        if item_fields & set(metrics):
            result.append(item)
    return result


# ─────────────────────────────────
# key 標準化
# ─────────────────────────────────


def _standardize_daily(items: list) -> list:
    """pk → identifier, sk → date，值轉適當格式"""
    result = []
    for item in items:
        row = {'identifier': item.pop('pk'), 'date': item.pop('sk')}
        item.pop('_xbrl_cumulative_fields', None)
        row.update(item)
        result.append(_convert_values(row))
    return result


def _standardize_monthly(items: list) -> list:
    """pk → identifier, sk → month，值轉適當格式"""
    result = []
    for item in items:
        row = {'identifier': item.pop('pk'), 'month': item.pop('sk')}
        item.pop('_xbrl_cumulative_fields', None)
        row.update(item)
        result.append(_convert_values(row))
    return result


def _standardize_quarterly(items: list) -> list:
    """pk → identifier, sk → calendar_year + calendar_quarter（去除 #tifrs suffix），值轉適當格式。
    同一季度多筆 #tifrs 記錄（如損益表 vs 資產負債表）會合併為單筆。
    """
    merged: dict = {}  # key: (identifier, year, quarter)
    for item in items:
        sk = item.pop('sk')
        sk_clean = sk.split('#')[0]
        parts = sk_clean.split('-')
        identifier = item.pop('pk')
        year = parts[0]
        quarter = parts[1] if len(parts) > 1 else ''
        item.pop('_xbrl_cumulative_fields', None)
        item.pop('_cumulative', None)

        merge_key = (identifier, year, quarter)
        if merge_key not in merged:
            merged[merge_key] = {
                'identifier': identifier,
                'calendar_year': year,
                'calendar_quarter': quarter,
            }
        # 合併欄位：先到先得（第一個非 None 值為準）
        existing = merged[merge_key]
        for k, v in item.items():
            if k not in existing or existing[k] is None:
                existing[k] = v

    return [_convert_values(row) for row in merged.values()]


def _standardize_yearly(items: list) -> list:
    """pk → identifier, sk → calendar_year，值轉適當格式，移除內部欄位"""
    result = []
    for item in items:
        row = {'identifier': item.pop('pk'), 'calendar_year': item.pop('sk')}
        item.pop('_cumulative', None)
        item.pop('_q4_values', None)
        item.pop('_xbrl_cumulative_fields', None)
        row.update(item)
        result.append(_convert_values(row))
    return result


def _standardize_info(item: dict) -> dict:
    """pk → identifier, 移除 sk，值轉適當格式"""
    if not item:
        return item
    row = {'identifier': item.pop('pk')}
    item.pop('sk', None)
    item.pop('_xbrl_cumulative_fields', None)
    row.update(item)
    return _convert_values(row)


# ─────────────────────────────────
# 指標篩選
# ─────────────────────────────────


def _filter_metrics(items: list, metrics: Optional[List[str]]) -> list:
    """依指定欄位篩選回傳資料，保留標準化後的 meta key，缺失的指標填入 null"""
    if not metrics:
        return items
    metrics_set = set(metrics)
    result = []
    for item in items:
        # 保留 meta key + 指定指標（存在則取值，不存在則 null）
        filtered = {k: v for k, v in item.items() if k in _STD_META_KEYS}
        has_any = False
        for m in metrics:
            val = item.get(m)
            filtered[m] = val
            if val is not None:
                has_any = True
        # 至少有一個指標有值才保留該筆記錄
        if has_any:
            result.append(filtered)
    return result


def _filter_item_metrics(item: dict, metrics: Optional[List[str]]) -> dict:
    """單筆資料的欄位篩選，保留標準化後的 meta key，缺失的指標填入 null"""
    if not metrics or not item:
        return item
    filtered = {k: v for k, v in item.items() if k in _STD_META_KEYS}
    for m in metrics:
        filtered[m] = item.get(m)
    return filtered


# ─────────────────────────────────
# 年度加總（內部使用 _cumulative 判斷，運算用 numeric）
# ─────────────────────────────────


def _build_cumulative_flags(items: list, metrics: Optional[List[str]]) -> list:
    """
    將 _xbrl_cumulative_fields 轉為 _cumulative dict（僅供年度加總內部使用）。
    每個指標欄位標示 0（單季值）或 1（累計值），
    然後移除原始的 _xbrl_cumulative_fields 欄位。
    """
    skip_keys = {'pk', 'sk', '_xbrl_cumulative_fields', '_cumulative'}
    result = []
    for item in items:
        cumulative_set = set(item.get('_xbrl_cumulative_fields', [])) or set()
        field_keys = metrics if metrics else [k for k in item.keys() if k not in skip_keys]
        item['_cumulative'] = {k: (1 if k in cumulative_set else 0) for k in field_keys if k in item}
        item.pop('_xbrl_cumulative_fields', None)
        result.append(item)
    return result


def _aggregate_to_yearly(items: list, metrics: Optional[List[str]]) -> list:
    """
    將四季單季值加總為年度值（依 XBRL 規則）：
    - _cumulative=0（單季值）：四季加總
    - _cumulative=1（累計值）：取 Q4 值
    內部運算使用 numeric，最終輸出由 _standardize_yearly 轉適當格式。
    """
    skip_keys = {'pk', 'sk', '_cumulative', '_xbrl_cumulative_fields'}
    yearly: dict = {}
    yearly_order: list = []

    for item in items:
        year = item['sk'].split('-')[0].split('#')[0]
        if year not in yearly:
            yearly[year] = {'pk': item['pk'], 'sk': year, '_q4_values': {}}
            yearly_order.append(year)
        cumulative_flags = item.get('_cumulative', {})

        field_keys = metrics if metrics else [k for k in item.keys() if k not in skip_keys]
        for k in field_keys:
            if k not in item:
                continue
            raw_v = item[k]
            num_v = _to_numeric(raw_v)

            if cumulative_flags.get(k, 0) == 1:
                # 累計值（時點值）：取最新季值（Q4 優先）
                yearly[year]['_q4_values'][k] = num_v if num_v is not None else raw_v
            else:
                # 單季值：加總
                if num_v is not None:
                    if k not in yearly[year]:
                        yearly[year][k] = 0
                    yearly[year][k] += num_v

    result = []
    for year in yearly_order:
        row = yearly[year]
        for k, v in row['_q4_values'].items():
            row[k] = v
        result.append(row)
    return result


# ─────────────────────────────────
# 資料頻率重採樣
# ─────────────────────────────────


def _is_period_complete(key: str, frequency: str) -> bool:
    """判斷指定期間是否已結束（未結束的期間不應回傳）"""
    today = date.today()
    try:
        if frequency == 'WEEKLY':
            year, week = int(key[:4]), int(key.split('W')[1])
            jan4 = date(year, 1, 4)
            start_of_week1 = jan4 - timedelta(days=jan4.isoweekday() - 1)
            week_end = start_of_week1 + timedelta(weeks=week - 1, days=6)
            return today > week_end
        elif frequency == 'MONTHLY':
            year, month = int(key[:4]), int(key[5:7])
            last_day = calendar.monthrange(year, month)[1]
            return today > date(year, month, last_day)
        elif frequency == 'QUARTERLY':
            year, q = int(key[:4]), int(key[-1])
            end_month = q * 3
            last_day = calendar.monthrange(year, end_month)[1]
            return today > date(year, end_month, last_day)
        elif frequency == 'YEARLY':
            return today > date(int(key[:4]), 12, 31)
    except (ValueError, IndexError):
        pass
    return True


def _resample_daily(data: list, frequency: str) -> list:
    """
    將日頻資料依指定頻率重採樣，取每個期間的最後一筆記錄。
    僅回傳已結束的完整期間。
    - DAILY: 不處理
    - WEEKLY: 依 ISO 週分組
    - MONTHLY: 依月份分組
    - QUARTERLY: 依季度分組
    - YEARLY: 依年度分組
    """
    if frequency == 'DAILY':
        return data
    groups: dict = {}
    for item in data:
        date_str = item.get('date', '')
        if not date_str or len(date_str) < 7:
            continue
        if frequency == 'WEEKLY':
            dt = datetime.strptime(date_str, '%Y-%m-%d')
            iso = dt.isocalendar()
            key = f'{iso[0]}-W{iso[1]:02d}'
        elif frequency == 'MONTHLY':
            key = date_str[:7]
        elif frequency == 'QUARTERLY':
            year = date_str[:4]
            month = int(date_str[5:7])
            key = f'{year}-Q{(month - 1) // 3 + 1}'
        elif frequency == 'YEARLY':
            key = date_str[:4]
        else:
            key = date_str
        groups[key] = item
    # 僅保留已結束的完整期間
    return [v for k, v in groups.items() if _is_period_complete(k, frequency)]


def _resample_monthly(data: list, frequency: str) -> list:
    """
    將月頻資料依指定頻率重採樣，取每個期間的最後一筆記錄。
    僅回傳已結束的完整期間。
    - MONTHLY: 不處理
    - QUARTERLY: 依季度分組
    - YEARLY: 依年度分組
    """
    if frequency == 'MONTHLY':
        return data
    groups: dict = {}
    for item in data:
        month_str = item.get('month', '')
        if not month_str or len(month_str) < 7:
            continue
        if frequency == 'QUARTERLY':
            year = month_str[:4]
            month = int(month_str[5:7])
            key = f'{year}-Q{(month - 1) // 3 + 1}'
        elif frequency == 'YEARLY':
            key = month_str[:4]
        else:
            return data
        groups[key] = item
    return [v for k, v in groups.items() if _is_period_complete(k, frequency)]


def _filter_incomplete_periods(data: list, frequency: str) -> list:
    """
    過濾未結束的期間（用於 quarterly / yearly 標準化後的資料）。
    根據 calendar_year + calendar_quarter 建構 key 後判斷期間是否已結束。
    """
    result = []
    for item in data:
        year = item.get('calendar_year', '')
        if frequency == 'YEARLY':
            key = str(year)
        elif frequency == 'QUARTERLY':
            quarter = item.get('calendar_quarter', '')
            key = f'{year}-{quarter}' if quarter else str(year)
        else:
            result.append(item)
            continue
        if _is_period_complete(key, frequency):
            result.append(item)
    return result


# ─────────────────────────────────
# Null 佔位列產生器
# ─────────────────────────────────


def _build_null_row(stock_code: str, meta_keys: dict, metrics: Optional[List[str]]) -> dict:
    """為查無資料的股票產生全 null 佔位列"""
    row = {'identifier': stock_code}
    for k, v in meta_keys.items():
        row[k] = v
    if metrics:
        for m in metrics:
            row[m] = None
    return row


def _deduplicate(values: List[str]) -> List[str]:
    """去除重複值，保留原始順序（適用於 stock_codes / metrics）"""
    seen = set()
    result = []
    for v in values:
        if v not in seen:
            seen.add(v)
            result.append(v)
    return result


def _apply_period_count(data: list, stock_codes: list, period_count: int, date_key: str = 'date') -> list:
    """每檔股票只保留最近 N 筆資料（依 date_key 降序取 period_count 筆）"""
    def _sort_key(row):
        """組合排序鍵：支援 quarterly 的 calendar_year + calendar_quarter"""
        primary = row.get(date_key) or ''
        secondary = row.get('calendar_quarter', '') if date_key == 'calendar_year' else ''
        return (primary, secondary)

    grouped = defaultdict(list)
    for row in data:
        grouped[row.get('identifier', '')].append(row)
    result = []
    for code in stock_codes:
        rows = grouped.get(code, [])
        rows.sort(key=_sort_key, reverse=True)
        result.extend(rows[:period_count])
    # 恢復升序
    result.sort(key=lambda x: (x.get('identifier', ''), _sort_key(x)))
    return result


# ─────────────────────────────────
# API 函式
# ─────────────────────────────────


async def query_daily(
    stock_codes: List[str], start_date: str, end_date: str,
    metrics: List[str], currency: str, frequency: str,
    db: TwDynamoDBClient, period_count: Optional[int] = None
) -> dict:
    """台股日頻指標查詢（支援多股票）"""
    stock_codes = _deduplicate(stock_codes)
    metrics = _deduplicate(metrics)
    start_time = time.perf_counter()

    async def _fetch(code: str) -> tuple:
        items = await db.query_range(TABLE_DAILY, code, start_date, end_date)
        data = TwDynamoDBClient.convert_decimals(items)
        data = _standardize_daily(data)
        data = _filter_metrics(data, metrics)
        data = _resample_daily(data, frequency)
        if data:
            return data, True
        return [_build_null_row(code, {'date': None}, metrics)], False

    results = await asyncio.gather(*[_fetch(code) for code in stock_codes])
    has_any_real = any(found for _, found in results)
    data = [row for rows, _ in results for row in rows]

    if not has_any_real:
        return not_found_response(', '.join(stock_codes), 'daily')

    data = _convert_currency(data, currency)
    if period_count:
        data = _apply_period_count(data, stock_codes, period_count, 'date')
    codes_str = ', '.join(stock_codes)
    return {
        'success': True,
        'message': f'Found {len(data)} records for {codes_str} ({frequency.lower()})',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': data
    }


async def query_monthly(
    stock_codes: List[str], start_month: str, end_month: str,
    metrics: List[str], currency: str, frequency: str,
    db: TwDynamoDBClient, period_count: int = 10
) -> dict:
    """台股月頻指標查詢（支援多股票）"""
    stock_codes = _deduplicate(stock_codes)
    metrics = _deduplicate(metrics)
    start_time = time.perf_counter()

    async def _fetch(code: str) -> tuple:
        items = await db.query_range(TABLE_MONTHLY, code, start_month, end_month)
        data = TwDynamoDBClient.convert_decimals(items)
        data = _standardize_monthly(data)
        data = _filter_metrics(data, metrics)
        data = _resample_monthly(data, frequency)
        if data:
            return data, True
        return [_build_null_row(code, {'month': None}, metrics)], False

    results = await asyncio.gather(*[_fetch(code) for code in stock_codes])
    has_any_real = any(found for _, found in results)
    data = [row for rows, _ in results for row in rows]

    if not has_any_real:
        return not_found_response(', '.join(stock_codes), 'monthly')

    data = _convert_currency(data, currency)
    if period_count:
        data = _apply_period_count(data, stock_codes, period_count, 'month')
    codes_str = ', '.join(stock_codes)
    return {
        'success': True,
        'message': f'Found {len(data)} records for {codes_str} ({frequency.lower()})',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': data
    }


async def query_quarterly(
    stock_codes: List[str], start_year: int, end_year: int,
    metrics: List[str], currency: str, frequency: str,
    db: TwDynamoDBClient, period_count: int = 10
) -> dict:
    """台股季頻指標查詢（支援多股票）"""
    stock_codes = _deduplicate(stock_codes)
    metrics = _deduplicate(metrics)
    start_time = time.perf_counter()
    sk_start = f'{start_year}-Q1'
    sk_end = f'{end_year}-Q4'

    async def _fetch(code: str) -> tuple:
        items = await db.query_range(TABLE_QUARTERLY, code, sk_start, sk_end)
        data = TwDynamoDBClient.convert_decimals(items)
        data = _filter_tifrs_records(data, metrics)
        if frequency == 'YEARLY':
            data = _build_cumulative_flags(data, metrics)
            data = _aggregate_to_yearly(data, metrics)
            data = _standardize_yearly(data)
        else:
            data = _standardize_quarterly(data)
        data = _filter_metrics(data, metrics)
        data = _filter_incomplete_periods(data, frequency)
        if data:
            return data, True
        meta = {'calendar_year': None, 'calendar_quarter': None} if frequency != 'YEARLY' else {'calendar_year': None}
        return [_build_null_row(code, meta, metrics)], False

    results = await asyncio.gather(*[_fetch(code) for code in stock_codes])
    has_any_real = any(found for _, found in results)
    data = [row for rows, _ in results for row in rows]

    if not has_any_real:
        return not_found_response(', '.join(stock_codes), 'quarterly')

    data = _convert_currency(data, currency)
    if period_count:
        date_key = 'calendar_year'
        data = _apply_period_count(data, stock_codes, period_count, date_key)
    codes_str = ', '.join(stock_codes)
    return {
        'success': True,
        'message': f'Found {len(data)} records for {codes_str} ({frequency.lower()})',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': data
    }


async def query_yearly(
    stock_codes: List[str], start_year: int, end_year: int,
    metrics: List[str], currency: str,
    db: TwDynamoDBClient, period_count: int = 10
) -> dict:
    """台股年頻指標查詢（支援多股票）"""
    stock_codes = _deduplicate(stock_codes)
    metrics = _deduplicate(metrics)
    start_time = time.perf_counter()

    async def _fetch(code: str) -> tuple:
        items = await db.query_range(TABLE_YEARLY, code, str(start_year), str(end_year))
        data = TwDynamoDBClient.convert_decimals(items)
        data = _standardize_yearly(data)
        data = _filter_metrics(data, metrics)
        data = _filter_incomplete_periods(data, 'YEARLY')
        if data:
            return data, True
        return [_build_null_row(code, {'calendar_year': None}, metrics)], False

    results = await asyncio.gather(*[_fetch(code) for code in stock_codes])
    has_any_real = any(found for _, found in results)
    data = [row for rows, _ in results for row in rows]

    if not has_any_real:
        return not_found_response(', '.join(stock_codes), 'yearly')

    data = _convert_currency(data, currency)
    if period_count:
        data = _apply_period_count(data, stock_codes, period_count, 'calendar_year')
    codes_str = ', '.join(stock_codes)
    return {
        'success': True,
        'message': f'Found {len(data)} records for {codes_str} (yearly)',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': data
    }


async def query_info(
    stock_codes: List[str], metrics: Optional[List[str]],
    db: TwDynamoDBClient
) -> dict:
    """台股基本資料查詢（支援多股票）"""
    stock_codes = _deduplicate(stock_codes)
    if metrics:
        metrics = _deduplicate(metrics)
    start_time = time.perf_counter()

    _composite_keys = (
        COMPOSITE_DAILY_METRICS | COMPOSITE_QUARTERLY_METRICS
        | COMPOSITE_YEARLY_METRICS | COMPOSITE_INFO_METRICS
    )

    async def _fetch(code: str) -> tuple:
        item = await db.get_item(TABLE_INFO, {'pk': code, 'sk': '_'})
        if not item:
            row = {'identifier': code}
            if metrics:
                for m in metrics:
                    row[m] = None
            return row, False
        data = TwDynamoDBClient.convert_decimals(item)
        data = _standardize_info(data)
        if data:
            for ck in _composite_keys:
                data.pop(ck, None)
        data = _filter_item_metrics(data, metrics)
        if data:
            return data, True
        return {'identifier': code}, False

    results = await asyncio.gather(*[_fetch(code) for code in stock_codes])
    has_any_real = any(found for _, found in results)
    data = [row for row, _ in results]

    if not has_any_real:
        return not_found_response(', '.join(stock_codes), 'info')

    codes_str = ', '.join(stock_codes)
    return {
        'success': True,
        'message': f'Found {len(data)} records for {codes_str} (info)',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': data
    }


# ─────────────────────────────────
# Composite（複合型指標）
# ─────────────────────────────────

# 各來源表的合法複合型指標
COMPOSITE_DAILY_METRICS = frozenset({
    'dividend_transfers', 'insider_holdings', 'public_notices',
    'holding_by_level', 'significant_news', 'holding_statistics',
    'holding_by_institution',
})

COMPOSITE_QUARTERLY_METRICS = frozenset({
    'china_investments', 'overseas_investments', 'financial_reports',
    'fund_holdings',
})

COMPOSITE_YEARLY_METRICS = frozenset({
    'shareholder_meetings',
})

COMPOSITE_INFO_METRICS = frozenset({
    'industry_level',
})


def _validate_composite_metrics(metrics: List[str], allowed: frozenset, label: str):
    """驗證 metrics 是否為合法的複合型指標，無效時回傳 JSONResponse"""
    invalid = [m for m in metrics if m not in allowed]
    if invalid:
        return invalid_metrics_response(set(invalid), set(allowed), label)
    return None


def _extract_composite_values(item: dict, metrics: List[str]):
    """
    從 DynamoDB 記錄中提取複合型指標值。
    回傳 (metric_values_dict, has_any_value)。
    缺失的指標填 null，空陣列視為 null。
    """
    has_any = False
    values = {}
    for m in metrics:
        raw = item.get(m)
        if raw is not None:
            parsed = _to_str(raw)
            if isinstance(parsed, list) and len(parsed) == 0:
                values[m] = None
            else:
                values[m] = parsed
                has_any = True
        else:
            values[m] = None
    return values, has_any


async def query_composite_daily(
    stock_codes: List[str], start_date: str, end_date: str,
    metrics: List[str],
    db: TwDynamoDBClient, period_count: Optional[int] = None
) -> dict:
    """台股日頻複合型指標查詢（支援多股票）"""
    stock_codes = _deduplicate(stock_codes)
    metrics = _deduplicate(metrics)
    start_time = time.perf_counter()
    err = _validate_composite_metrics(metrics, COMPOSITE_DAILY_METRICS, 'daily')
    if err:
        return err

    async def _fetch(code: str) -> tuple:
        items = await db.query_range(TABLE_DAILY, code, start_date, end_date)
        items = TwDynamoDBClient.convert_decimals(items)
        rows = []
        for item in items:
            values, has_any = _extract_composite_values(item, metrics)
            if not has_any:
                continue
            row = {'identifier': item['pk'], 'date': item['sk']}
            row.update(values)
            rows.append(row)
        if rows:
            return rows, True
        return [_build_null_row(code, {'date': None}, metrics)], False

    results = await asyncio.gather(*[_fetch(code) for code in stock_codes])
    has_any_real = any(found for _, found in results)
    data = [row for rows, _ in results for row in rows]

    if not has_any_real:
        codes_str = ', '.join(stock_codes)
        return not_found_response(codes_str, 'composite daily')

    codes_str = ', '.join(stock_codes)
    if period_count:
        data = _apply_period_count(data, stock_codes, period_count, 'date')
    return {
        'success': True,
        'message': f'Found {len(data)} records for {codes_str} ({", ".join(metrics)})',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': data
    }


async def query_composite_quarterly(
    stock_codes: List[str], start_year: int, end_year: int,
    metrics: List[str],
    db: TwDynamoDBClient, period_count: int = 10
) -> dict:
    """台股季頻複合型指標查詢（支援多股票）"""
    stock_codes = _deduplicate(stock_codes)
    metrics = _deduplicate(metrics)
    start_time = time.perf_counter()
    err = _validate_composite_metrics(metrics, COMPOSITE_QUARTERLY_METRICS, 'quarterly')
    if err:
        return err
    sk_start = f'{start_year}-Q1'
    sk_end = f'{end_year}-Q4'

    async def _fetch(code: str) -> tuple:
        items = await db.query_range(TABLE_QUARTERLY, code, sk_start, sk_end)
        items = TwDynamoDBClient.convert_decimals(items)
        items = _filter_tifrs_records(items, metrics)

        # 合併同一季度的多筆 #tifrs 記錄
        merged: dict = {}
        for item in items:
            sk = item['sk']
            sk_clean = sk.split('#')[0]
            parts = sk_clean.split('-')
            merge_key = (item['pk'], parts[0], parts[1] if len(parts) > 1 else '')
            if merge_key not in merged:
                merged[merge_key] = dict(item)
            else:
                for k, v in item.items():
                    if k not in merged[merge_key] or merged[merge_key][k] is None:
                        merged[merge_key][k] = v

        rows = []
        for (identifier, year, quarter), merged_item in merged.items():
            values, has_any = _extract_composite_values(merged_item, metrics)
            if not has_any:
                continue
            row = {
                'identifier': identifier,
                'calendar_year': year,
                'calendar_quarter': quarter
            }
            row.update(values)
            rows.append(row)
        if rows:
            return rows, True
        return [_build_null_row(code, {'calendar_year': None, 'calendar_quarter': None}, metrics)], False

    results = await asyncio.gather(*[_fetch(code) for code in stock_codes])
    has_any_real = any(found for _, found in results)
    data = [row for rows, _ in results for row in rows]

    if not has_any_real:
        codes_str = ', '.join(stock_codes)
        return not_found_response(codes_str, 'composite quarterly')

    codes_str = ', '.join(stock_codes)
    if period_count:
        data = _apply_period_count(data, stock_codes, period_count, 'calendar_year')
    return {
        'success': True,
        'message': f'Found {len(data)} records for {codes_str} ({", ".join(metrics)})',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': data
    }


async def query_composite_yearly(
    stock_codes: List[str], start_year: int, end_year: int,
    metrics: List[str],
    db: TwDynamoDBClient, period_count: int = 10
) -> dict:
    """台股年頻複合型指標查詢（支援多股票）"""
    stock_codes = _deduplicate(stock_codes)
    metrics = _deduplicate(metrics)
    start_time = time.perf_counter()
    err = _validate_composite_metrics(metrics, COMPOSITE_YEARLY_METRICS, 'yearly')
    if err:
        return err

    async def _fetch(code: str) -> tuple:
        items = await db.query_range(TABLE_YEARLY, code, str(start_year), str(end_year))
        items = TwDynamoDBClient.convert_decimals(items)
        rows = []
        for item in items:
            values, has_any = _extract_composite_values(item, metrics)
            if not has_any:
                continue
            row = {'identifier': item['pk'], 'calendar_year': item['sk']}
            row.update(values)
            rows.append(row)
        if rows:
            return rows, True
        return [_build_null_row(code, {'calendar_year': None}, metrics)], False

    results = await asyncio.gather(*[_fetch(code) for code in stock_codes])
    has_any_real = any(found for _, found in results)
    data = [row for rows, _ in results for row in rows]

    if not has_any_real:
        codes_str = ', '.join(stock_codes)
        return not_found_response(codes_str, 'composite yearly')

    codes_str = ', '.join(stock_codes)
    if period_count:
        data = _apply_period_count(data, stock_codes, period_count, 'calendar_year')
    return {
        'success': True,
        'message': f'Found {len(data)} records for {codes_str} ({", ".join(metrics)})',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': data
    }


async def query_composite_info(
    stock_codes: List[str], metrics: Optional[List[str]],
    db: TwDynamoDBClient
) -> dict:
    """台股基本資料複合型指標查詢（支援多股票）"""
    stock_codes = _deduplicate(stock_codes)
    if metrics:
        metrics = _deduplicate(metrics)
    start_time = time.perf_counter()

    if metrics:
        err = _validate_composite_metrics(metrics, COMPOSITE_INFO_METRICS, 'info')
        if err:
            return err

    async def _fetch(code: str) -> tuple:
        item = await db.get_item(TABLE_INFO, {'pk': code, 'sk': '_'})
        if not item:
            row = {'identifier': code}
            target = list(metrics) if metrics else list(COMPOSITE_INFO_METRICS)
            for m in target:
                row[m] = None
            return row, False

        item = TwDynamoDBClient.convert_decimals(item)
        target_metrics = list(metrics) if metrics else list(COMPOSITE_INFO_METRICS)

        result = {'identifier': code}
        has_any = False
        for m in target_metrics:
            val = item.get(m)
            result[m] = _to_str(val) if val is not None else None
            if val is not None:
                has_any = True
        return result, has_any

    results = await asyncio.gather(*[_fetch(code) for code in stock_codes])
    has_any_real = any(found for _, found in results)
    data = [row for row, _ in results]

    if not has_any_real:
        codes_str = ', '.join(stock_codes)
        return not_found_response(codes_str, 'composite info')

    codes_str = ', '.join(stock_codes)
    return {
        'success': True,
        'message': f'Found {len(data)} records for {codes_str} ({", ".join(metrics if metrics else list(COMPOSITE_INFO_METRICS))})',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': data
    }


