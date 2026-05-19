from __future__ import annotations
from fastapi import HTTPException, status
from typing import List, Dict, Any, Final, Optional
from datetime import datetime, timedelta
import time, asyncio

from app.utils.error_logger import ErrorLogger
from app.adapters.spgmi_client import SPGMIClient

_logger = ErrorLogger(service_name='market_technical')
_client = SPGMIClient()

_INVALID_TOKENS = ('Data Unavailable', 'Not Entitled', 'Invalid Identifier')
_SUPPORTED_CURRENCIES = frozenset({
    'USD','EUR','JPY','GBP','CNY','HKD','TWD',
    'KRW','AUD','CAD','CHF','SGD','INR','BRL','MXN',
})

def _to_f(v: Any) -> float:
    if v is None: return 0.0
    try: return float(v)
    except (ValueError, TypeError): return 0.0

def _safe_div(n: float, d: float, default: float = 0.0) -> float:
    return (n / d) if d else default

def _parse_date(d: Any) -> datetime:
    if not d: return datetime.min
    try: return datetime.strptime(str(d).split(' ')[0], '%m/%d/%Y')
    except Exception:
        try: return datetime.strptime(str(d).split('T')[0], '%Y-%m-%d')
        except Exception: return datetime.min

def _clean(v: Any) -> Any:
    if isinstance(v, str):
        for t in _INVALID_TOKENS:
            if t in v: return None
    return v

def _clean_num(v: Any) -> str:
    """Strip commas from S&P raw numeric strings (e.g. '1,234.56' → '1234.56')"""
    if isinstance(v, str): return v.replace(',', '')
    return v

def _validate_currency(currency: str):
    if currency not in _SUPPORTED_CURRENCIES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f'Unsupported currency: {currency}')

# ═══════════════════════════════════════════════════════════════════════════════
# Technical Indicators (原 technical_service.py — 從 S&P 日股價計算技術指標)
# ═══════════════════════════════════════════════════════════════════════════════

# ── SMA 天數 ──
SMA_WINDOWS = (5, 10, 20, 60, 120, 240)
# ── EMA 天數 (含 MACD 用的 12, 26) ──
EMA_WINDOWS = (3, 5, 8, 10, 12, 13, 20, 26, 60, 120, 240)

# ── 允許的 metric key ──
TECHNICAL_ALLOWED = frozenset({
    # SMA
    'sma_5d', 'sma_10d', 'sma_20d', 'sma_60d', 'sma_120d', 'sma_240d',
    # EMA
    'ema_5d', 'ema_10d', 'ema_20d', 'ema_60d', 'ema_120d', 'ema_240d',
    # Price Change
    'daily_price_change', 'daily_price_change_pct',
    # Avg Trading Price
    'avg_trading_price',
    # BIAS
    'bias_60d',
    # Raw
    'daily_close',
    # ── Level 3-5: MACD ──
    'dif_12_26', 'dif_sma_9d', 'dem_9', 'macd_histogram',
    # ── Level 3-5: KD (Stochastic) ──
    'rsv', 'kvalue_9d', 'dvalue_9d',
    # ── Level 3-5: StockTed 多空防守線 ──
    'tu_line', 'td_line', 'tm_line', 'wd_line', 'md_line',
    # ── Level 4: BIAS_TM_EMA (scalar) ──
    'bias_tm_5ema', 'bias_tm_10ema',
    'bias_tm_20ema', 'bias_tm_60ema',
    # ── N月報酬率 ──
    'price_change_pct_1m', 'price_change_pct_3m',
    'price_change_pct_6m', 'price_change_pct_12m',
    # ── 月線均線 ──
    'sma_5m_monthly', 'sma_20m_monthly', 'sma_60m_monthly',
    # ── 月度衍生 ──
    'price_change_monthly', 'price_change_pct_monthly',
    # ── 防守線距離 ──
    'price_to_tu_yesterday', 'price_to_td_yesterday', 'price_to_tm_yesterday',
    # ── 均線排列/交叉 ──
    'sma_bull', 'ema_bull', 'sma_golden_cross_20_60',
    # ── 周轉率 ──
    'turnover_rate_1d', 'turnover_rate_3d',
    # ── 均量 ──
    'avg_trading_shares_5_10d',
})


# ──────────────────────────────────────────────
# Data Fetch
# ──────────────────────────────────────────────

async def _fetch_daily_data(
    stock_code: str, currency: str, start_date: str, end_date: str
) -> List[Dict[str, Any]]:
    """
    取得日頻率 OHLCV + 成交金額 數據
    S&P mnemonics:
      IQ_CLOSEPRICE, IQ_OPENPRICE, IQ_HIGHPRICE, IQ_LOWPRICE, IQ_VOLUME
    """
    raw = await _client.request('get_pricing_info_time_series', {
        'identifiers': [stock_code],
        'properties': {
            'startDate': start_date,
            'endDate': end_date,
            'currencyId': currency,
            'frequency': 'Daily',
            'currencyConversionModeId': 'HISTORICAL',
        },
    })
    if not raw:
        return []
    rows = raw if isinstance(raw, list) else raw.get('data', []) if isinstance(raw, dict) else []
    result: List[Dict[str, Any]] = []
    for row in rows:
        ds = row.get('date') or row.get('pricingDate') or row.get('asOfDate')
        dt = _parse_date(ds)
        if dt.year <= 1:
            continue
        cleaned: Dict[str, Any] = {
            'datetime': dt,
            '_date_str': dt.strftime('%Y-%m-%d'),
            'close': _to_f(_clean_num(_clean(row.get('IQ_CLOSEPRICE')))),
            'open': _to_f(_clean_num(_clean(row.get('IQ_OPENPRICE')))),
            'high': _to_f(_clean_num(_clean(row.get('IQ_HIGHPRICE')))),
            'low': _to_f(_clean_num(_clean(row.get('IQ_LOWPRICE')))),
            'volume': _to_f(_clean_num(_clean(row.get('IQ_VOLUME')))),
            'vwap': _to_f(_clean_num(_clean(row.get('IQ_VWAP')))),
            'identifier': row.get('Identifier', stock_code),
        }
        if cleaned['close'] > 0:
            result.append(cleaned)
    result.sort(key=lambda x: x['datetime'])
    return result


async def _fetch_shares_outstanding_daily(
    stock_code: str, currency: str, start_date: str, end_date: str
) -> Dict[str, float]:
    """
    取得 IQ_SHARESOUTSTANDING (流通在外股數) 日頻率數據
    PHP: NumberOfSharesIssued — 用於 TradingTurnoverRate 計算
    S&P: get_market_info_time_series → IQ_SHARESOUTSTANDING
    """
    raw = await _client.request('get_market_info_time_series', {
        'identifiers': [stock_code],
        'properties': {
            'startDate': start_date,
            'endDate': end_date,
            'currencyId': currency,
            'frequency': 'Daily',
            'currencyConversionModeId': 'HISTORICAL',
        },
    })
    if not raw:
        return {}
    rows = raw if isinstance(raw, list) else raw.get('data', []) if isinstance(raw, dict) else []
    result: Dict[str, float] = {}
    for row in rows:
        ds = row.get('date') or row.get('pricingDate') or row.get('asOfDate')
        so = row.get('IQ_SHARESOUTSTANDING')
        if ds and so is not None:
            so_clean = _clean(so)
            if so_clean is not None:
                dt = _parse_date(ds)
                if dt.year > 1:
                    result[dt.strftime('%Y-%m-%d')] = _to_f(so_clean)
    return result

# ──────────────────────────────────────────────
# Technical Indicator Calculations
# ──────────────────────────────────────────────

def _compute_sma(data: List[Dict], n: int, key: str = 'close') -> Dict[str, float]:
    """
    計算 N日 Simple Moving Average
    回傳 {date_str: sma_value}
    """
    result: Dict[str, float] = {}
    values = [r[key] for r in data]
    for i in range(len(data)):
        if i < n - 1:
            continue
        window = values[i - n + 1: i + 1]
        result[data[i]['_date_str']] = sum(window) / len(window)
    return result


def _compute_ema(data: List[Dict], n: int, sma_map: Dict[str, float], key: str = 'close') -> Dict[str, float]:
    """
    計算 N日 EMA
    PHP 公式 (line 19345-19361):
      k = 2 / (N + 1)
      EMA[t] = prev_EMA × (1 - k) + Close[t] × k
      初始值 = SMA[N] (第 N 天的 SMA 值)

    source_accounts 在 PHP: ['DailyClose', 'Price_NDays_avg']
    b_data = Price_NDays_avg (SMA), 作為 late_EMA 的 fallback seed
    """
    k = 2.0 / (n + 1)
    result: Dict[str, float] = {}
    prev_ema: Optional[float] = None

    for r in data:
        ds = r['_date_str']
        val = r[key]
        cal_value = val * k

        if prev_ema is not None:
            # 正常 EMA 計算
            ema = prev_ema * (1 - k) + cal_value
            result[ds] = ema
            prev_ema = ema
        else:
            # 尚未有 prev_ema → 用 SMA 作為 seed (與 PHP b_data fallback 相同)
            if ds in sma_map and sma_map[ds]:
                prev_ema = sma_map[ds]
                # PHP: 第一天有 seed 時不輸出 EMA，從下一天開始
                # 但 seed 本身用來初始化 prev_ema

    return result


def _compute_price_change(data: List[Dict]) -> Dict[str, float]:
    """
    PHP DailyPriceChange (非台股):
    value[date] = Close[t] - Close[t-1]
    """
    result: Dict[str, float] = {}
    for i in range(1, len(data)):
        curr = data[i]['close']
        prev = data[i - 1]['close']
        if curr != 0 and prev != 0:
            result[data[i]['_date_str']] = curr - prev
    return result


def _compute_price_change_pct(data: List[Dict]) -> Dict[str, float]:
    """
    PHP DailyPriceChange_Percent (非台股):
    value[date] = (Close[t] - Close[t-1]) / Close[t-1] × 100
    """
    result: Dict[str, float] = {}
    for i in range(1, len(data)):
        curr = data[i]['close']
        prev = data[i - 1]['close']
        if curr != 0 and prev != 0:
            result[data[i]['_date_str']] = (curr - prev) / prev * 100
    return result


def _compute_avg_trading_price(data: List[Dict]) -> Dict[str, float]:
    """
    PHP DailyAverageTradingPrice (line 19536-19560):
    source_accounts = ['DailyTradingValue', 'DailyTradingShares', 'DailyClose']
    公式: TradingValue / TradingShares, fallback to DailyClose

    ua-gidp: 使用 S&P IQ_VWAP (Volume-Weighted Average Price) 作為成交均價，
    等同 PHP 的 TradingValue / TradingShares。
    若 VWAP 不可用，fallback 到 Close（與 PHP 相同）。
    """
    result: Dict[str, float] = {}
    for r in data:
        vwap = r.get('vwap', 0.0)
        close = r['close']
        if vwap and vwap > 0:
            result[r['_date_str']] = vwap
        elif close > 0:
            result[r['_date_str']] = close
    return result


def _compute_bias(data: List[Dict], sma_map: Dict[str, float]) -> Optional[float]:
    """
    PHP BIAS_60Days:
    (Close - SMA_60) / SMA_60 × 100

    PHP 原始碼 (line 19284-19292):
    $a_value = cal_last_value($a_data)   -- DailyClose 最新值
    $b_value = cal_last_value($b_data)   -- Price_60Days_avg 最新值
    $value = ($a_value - $b_value) / $b_value * 100

    PHP 回傳 scalar（單一值）。
    """
    if not data or not sma_map:
        return None
    latest_close = data[-1]['close']
    latest_date = data[-1]['_date_str']
    sma_val = sma_map.get(latest_date)
    if sma_val and sma_val != 0 and latest_close > 0:
        return (latest_close - sma_val) / sma_val * 100
    return None


# ──────────────────────────────────────────────
# Level 3-5: MACD Indicator Family
# ──────────────────────────────────────────────

def _compute_dif(ema_12: Dict[str, float], ema_26: Dict[str, float]) -> Dict[str, float]:
    """
    PHP DIF_12_26 (line 19475-19488):
    DIF = EMA_12D - EMA_26D
    """
    result: Dict[str, float] = {}
    for ds in ema_12:
        v26 = ema_26.get(ds)
        if v26 is not None:
            result[ds] = ema_12[ds] - v26
    return result


def _compute_dif_sma_9d(dif_map: Dict[str, float]) -> Dict[str, float]:
    """
    PHP DIF_SMA_9D (line 19489-19497):
    DIF 的 9日 SMA (Signal Line)
    PHP 用 cal_every_func(DIF, 'Days_9') → 每日以前9日 DIF 做平均
    """
    result: Dict[str, float] = {}
    dates = sorted(dif_map.keys())
    for i in range(len(dates)):
        if i < 8:
            continue
        window = [dif_map[dates[j]] for j in range(i - 8, i + 1)]
        result[dates[i]] = sum(window) / len(window)
    return result


def _compute_dem_9(dif_map: Dict[str, float], dif_sma_map: Dict[str, float]) -> Dict[str, float]:
    """
    PHP DEM_9 (line 19294-19363):
    DEM_9 uses the same EMA calculation engine as regular EMA.
    source_accounts = ['DIF_12_26', 'DIF_SMA_9D']
    a_data = DIF_12_26, b_data = DIF_SMA_9D (used as seed/fallback)
    k = 2 / (9 + 1) = 0.2, EMA of DIF with seed from DIF_SMA_9D

    This is the MACD Signal line (EMA of DIF, period=9).
    """
    k = 2.0 / (9 + 1)
    result: Dict[str, float] = {}
    prev_ema: Optional[float] = None

    for ds in sorted(dif_map.keys()):
        val = dif_map[ds]
        cal_value = val * k

        if prev_ema is not None:
            ema = prev_ema * (1 - k) + cal_value
            result[ds] = ema
            prev_ema = ema
        else:
            # Use DIF_SMA_9D as seed (same as PHP b_data fallback)
            if ds in dif_sma_map and dif_sma_map[ds]:
                prev_ema = dif_sma_map[ds]

    return result


def _compute_macd_histogram(dem_map: Dict[str, float], dif_map: Dict[str, float]) -> Dict[str, float]:
    """
    PHP MACD_Histogram (line 19437-19448):
    source_accounts = ['DEM_9', 'DIF_12_26']
    a_data = DEM_9, b_data = DIF_12_26
    value[date] = round(DIF_12_26 - DEM_9, 2)

    Note: PHP iterates b_data (DIF) and subtracts a_data (DEM):
      value[b_date] = round(b_value - a_value, 2)
    """
    result: Dict[str, float] = {}
    for ds in dif_map:
        dem_v = dem_map.get(ds, 0.0)
        result[ds] = round(dif_map[ds] - dem_v, 2)
    return result


# ──────────────────────────────────────────────
# Level 3-5: KD Stochastic Indicator Family
# ──────────────────────────────────────────────

def _compute_rsv(data: List[Dict], period: int = 9) -> Dict[str, float]:
    """
    PHP RowStochasticoscillatorValue (line 19845-19869):
    RSV = 100 × (Close - 9日最低Low) / (9日最高High - 9日最低Low)

    PHP iterates in reverse (krsort), taking top-9 elements for Low/High,
    then removes processed dates. ua-gidp iterates forward with a sliding window.
    """
    result: Dict[str, float] = {}
    for i in range(len(data)):
        if i < period - 1:
            continue
        window = data[i - period + 1: i + 1]
        low_min = min(r['low'] for r in window)
        high_max = max(r['high'] for r in window)
        close = data[i]['close']
        diff = high_max - low_min
        if diff != 0:
            result[data[i]['_date_str']] = round(100 * (close - low_min) / diff, 2)
        else:
            result[data[i]['_date_str']] = 0.0
    return result


def _compute_kvalue(rsv_map: Dict[str, float]) -> Dict[str, float]:
    """
    PHP Kvalue_9D (line 19871-19885):
    K = (1/3) × RSV + (2/3) × prev_K  (初始值=50)

    PHP logic:
      $temp_value = 50 (default)
      if($late_value): $temp_value = $late_value
      $late_value = (1/3)*RSV + (2/3)*$temp_value
    """
    result: Dict[str, float] = {}
    prev_k = 50.0  # PHP: initial temp_value = 50
    for ds in sorted(rsv_map.keys()):
        rsv = rsv_map[ds]
        k = (1.0 / 3.0) * rsv + (2.0 / 3.0) * prev_k
        result[ds] = k
        prev_k = k
    return result


def _compute_dvalue(k_map: Dict[str, float]) -> Dict[str, float]:
    """
    PHP Dvalue_9D (line 19871-19885, same case block):
    D = (1/3) × K + (2/3) × prev_D  (初始值=50)
    Uses exact same formula as K but with K values as input.
    """
    result: Dict[str, float] = {}
    prev_d = 50.0
    for ds in sorted(k_map.keys()):
        kv = k_map[ds]
        d = (1.0 / 3.0) * kv + (2.0 / 3.0) * prev_d
        result[ds] = d
        prev_d = d
    return result


# ──────────────────────────────────────────────
# Level 3-5: StockTed 多空防守線
# ──────────────────────────────────────────────

def _compute_stockted_lines(data: List[Dict], avg_price_map: Dict[str, float]) -> Dict[str, Dict[str, float]]:
    """
    PHP StockTed 多空防守線 (line 19498-19545, 19597-19616):

    TU (空防守 / Upper Defense):
      ((7.896 × High) - (3.396 × Low) + (2.5 × Close)) / 7
      上限: min(TU, Close × 1.095)   -- 個股(非大盤)才有上限

    TD (多防守 / Lower Defense):
      ((7.896 × Low) - (3.396 × High) + (2.5 × Close)) / 7
      下限: max(TD, Close × 0.905)   -- 個股(非大盤)才有下限

    TM (多空點 / Mid Point):
      PHP TM_line_StockTed (line 19597-19616):
      source_accounts = ['DailyClose', 'DailyLow', 'DailyHigh', 'DailyAverageTradingPrice']
      TM = (((13/12 × High) + (13/12 × Low) + (5/6 × Close)) / 3 + AvgPrice) / 2

    回傳格式: {'tu': {date: val}, 'td': {date: val}, 'tm': {date: val}}
    """
    tu: Dict[str, float] = {}
    td: Dict[str, float] = {}
    tm: Dict[str, float] = {}

    for r in data:
        ds = r['_date_str']
        close = r['close']
        low = r['low']
        high = r['high']

        if close <= 0:
            continue

        # TU: ((7.896 × High) - (3.396 × Low) + (2.5 × Close)) / 7
        tu_val = round(((7.896 * high) - (3.396 * low) + (2.5 * close)) / 7, 2)
        compare_val = close * 1.095
        tu[ds] = min(tu_val, compare_val)

        # TD: ((7.896 × Low) - (3.396 × High) + (2.5 × Close)) / 7
        td_val = round(((7.896 * low) - (3.396 * high) + (2.5 * close)) / 7, 2)
        compare_val = close * 0.905
        td[ds] = max(td_val, compare_val)

        # TM: (((13/12 × High) + (13/12 × Low) + (5/6 × Close)) / 3 + AvgPrice) / 2
        tm_basic = ((13.0 / 12.0 * high) + (13.0 / 12.0 * low) + (5.0 / 6.0 * close)) / 3.0
        avg_p = avg_price_map.get(ds, close)
        tm[ds] = round((tm_basic + avg_p) / 2, 2)

    return {'tu': tu, 'td': td, 'tm': tm}


def _compute_wd_md_lines(data: List[Dict]) -> Dict[str, Dict[str, float]]:
    """
    PHP WD_line_StockTed / MD_line_StockTed (line 19793-19844):

    PHP 使用 spec_transfer_date 將日數據按自然週/月分組：
    - WD: 按 ISO 週 (date('W')) 分組
    - MD: 按月份 (YYYYMM) 分組

    每個週期取：
    - Close → last (該週/月最後一天收盤價)
    - Low   → min  (該週/月最低價)
    - High  → max  (該週/月最高價)

    公式: round(((High_max × 37/12) + (Low_min × 37/12) + (Close_last × 5/6)) / 7, 2)

    輸出: 將該週期的值 broadcast 到該週期內的每一天
    """
    from collections import OrderedDict

    wd: Dict[str, float] = {}
    md: Dict[str, float] = {}

    if not data:
        return {'wd': wd, 'md': md}

    # ── 按週分組 (WD) ──
    # PHP: date('W', strtotime($date)) → ISO week number
    # 用 (year, iso_week) 作為 key，因為跨年時 week number 會重複
    week_groups: Dict[tuple, List[Dict]] = OrderedDict()
    for r in data:
        dt = r['datetime']
        iso_year, iso_week, _ = dt.isocalendar()
        key = (iso_year, iso_week)
        week_groups.setdefault(key, []).append(r)

    # 計算每週的值，broadcast 到每天
    for key, rows in week_groups.items():
        close_last = rows[-1]['close']  # last day of week
        low_min = min(r['low'] for r in rows)
        high_max = max(r['high'] for r in rows)
        val = round(((high_max * 37 / 12) + (low_min * 37 / 12) + (close_last * 5 / 6)) / 7, 2)
        for r in rows:
            wd[r['_date_str']] = val

    # ── 按月分組 (MD) ──
    # PHP: substr($date, 0, 6) → YYYYMM
    month_groups: Dict[str, List[Dict]] = OrderedDict()
    for r in data:
        ym = r['_date_str'][:7]  # YYYY-MM
        month_groups.setdefault(ym, []).append(r)

    # 計算每月的值，broadcast 到每天
    for ym, rows in month_groups.items():
        close_last = rows[-1]['close']  # last day of month
        low_min = min(r['low'] for r in rows)
        high_max = max(r['high'] for r in rows)
        val = round(((high_max * 37 / 12) + (low_min * 37 / 12) + (close_last * 5 / 6)) / 7, 2)
        for r in rows:
            md[r['_date_str']] = val

    return {'wd': wd, 'md': md}


def _compute_bias_tm_ema(
    tm_map: Dict[str, float],
    ema_map: Dict[str, float],
) -> Optional[float]:
    """
    PHP BIAS_TM_NEMA (line 19617-19642):
    source_accounts = ['TM_line_StockTed', 'EMA_ND']
    BIAS = (TM_latest - EMA_latest) / EMA_latest × 100

    PHP only returns a scalar (latest value, not time series).
    """
    if not tm_map or not ema_map:
        return None
    latest_tm_date = max(tm_map.keys())
    tm_val = tm_map[latest_tm_date]
    ema_val = ema_map.get(latest_tm_date)
    if ema_val and ema_val != 0:
        return (tm_val - ema_val) / ema_val * 100
    return None


# ──────────────────────────────────────────────
# N月報酬率 (price_change_pct_NM)
# ──────────────────────────────────────────────

def _compute_n_month_return(data: List[Dict], months: int) -> Optional[float]:
    """
    PHP cal_ChangePercent (line 25903-25922):
    取最新價與 N 個月前的價做報酬率計算
    value = (latest / n_months_ago - 1) × 100

    PHP 回傳 scalar（單一值），不是 timeseries。
    """
    from dateutil.relativedelta import relativedelta
    if not data:
        return None
    sorted_data = sorted(data, key=lambda x: x['_date_str'])
    latest_close = sorted_data[-1]['close']
    latest_date = sorted_data[-1]['_date_str']
    target_dt = datetime.strptime(latest_date, '%Y-%m-%d') - relativedelta(months=months)
    target_str = target_dt.strftime('%Y-%m-%d')
    # find closest date <= target
    past_val = None
    for r in reversed(sorted_data):
        if r['_date_str'] <= target_str:
            past_val = r['close']
            break
    if past_val and past_val != 0 and latest_close and latest_close != 0:
        return (latest_close / past_val - 1) * 100
    return None


# ──────────────────────────────────────────────
# 月線均線 (Monthly SMA)
# ──────────────────────────────────────────────

def _compute_monthly_close(data: List[Dict]) -> List[Dict]:
    """將日數據轉換為月數據 (每月最後一天收盤價)"""
    monthly: Dict[str, Dict] = {}
    for r in data:
        ym = r['_date_str'][:7]  # YYYY-MM
        monthly[ym] = r  # 會被最後一天覆蓋
    result = []
    for ym in sorted(monthly.keys()):
        r = monthly[ym]
        result.append({
            'datetime': r['datetime'],
            '_date_str': ym.replace('-', ''),  # YYYYMM
            'close': r['close'],
            'high': r['high'],
            'low': r['low'],
            'open': r['open'],
        })
    return result


def _compute_monthly_sma(monthly_data: List[Dict], n: int) -> Dict[str, float]:
    """
    PHP Price_5MA_Month / 20MA / 60MA (line 20634-20648):
    取月收盤價的 N 月 SMA (滾動窗口平均)
    """
    result: Dict[str, float] = {}
    values = [r['close'] for r in monthly_data]
    for i in range(len(monthly_data)):
        if i < n - 1:
            continue
        window = values[i - n + 1: i + 1]
        result[monthly_data[i]['_date_str']] = sum(window) / len(window)
    return result


# ──────────────────────────────────────────────
# 月度衍生 (Monthly Price Change)
# ──────────────────────────────────────────────

def _compute_monthly_price_change(monthly_data: List[Dict]) -> Dict[str, float]:
    """
    PHP DailyPriceChange_Month: 月漲跌 (元)
    Close[month] - Close[month-1]
    """
    result: Dict[str, float] = {}
    for i in range(1, len(monthly_data)):
        curr = monthly_data[i]['close']
        prev = monthly_data[i - 1]['close']
        if curr != 0 and prev != 0:
            result[monthly_data[i]['_date_str']] = curr - prev
    return result


def _compute_monthly_price_change_pct(monthly_data: List[Dict]) -> Dict[str, float]:
    """
    PHP DailyPriceChange_Percent_Month: 月漲跌幅 (%)
    (Close[month] - Close[month-1]) / Close[month-1] × 100
    """
    result: Dict[str, float] = {}
    for i in range(1, len(monthly_data)):
        curr = monthly_data[i]['close']
        prev = monthly_data[i - 1]['close']
        if curr != 0 and prev != 0:
            result[monthly_data[i]['_date_str']] = (curr - prev) / prev * 100
    return result


# ──────────────────────────────────────────────
# 防守線距離 (PriceTo TU/TD/TM)
# ──────────────────────────────────────────────

def _compute_price_to_stockted(
    data: List[Dict],
    stockted_map: Dict[str, float],
    line_type: str,
) -> Optional[float]:
    """
    PHP PriceToTU/TD/TM_Yesterday_StockTed (line 19727-19742):
    value = Close_latest / StockTed_line[yesterday]

    PHP: a_data = DailyClose, b_data = TU/TD/TM_line_StockTed
    use_number = 1 (Yesterday)
    a_value = cal_last_value(a_data)  -- 最新收盤價
    use_date = a_dates[1]  -- 前一天
    value = a_value / b_data[use_date]  (if b != 0)
    """
    if not data or not stockted_map:
        return None
    sorted_dates = sorted(stockted_map.keys())
    if len(sorted_dates) < 2:
        return None
    latest_close = data[-1]['close']
    yesterday_date = sorted_dates[-2]
    yesterday_val = stockted_map.get(yesterday_date)
    if yesterday_val and yesterday_val != 0 and latest_close > 0:
        return latest_close / yesterday_val
    return None


# ──────────────────────────────────────────────
# 均線排列/交叉
# ──────────────────────────────────────────────

def _compute_sma_bull(
    sma_20: Dict[str, float], sma_60: Dict[str, float],
    sma_120: Dict[str, float], sma_240: Dict[str, float],
) -> int:
    """
    PHP Indicators_SMA_Bull (line 24890-24917):
    連續3天 SMA20 > SMA60 > SMA120 > SMA240 → 1, 否則 0
    """
    common_dates = sorted(set(sma_20) & set(sma_60) & set(sma_120) & set(sma_240))
    if len(common_dates) < 3:
        return 0
    day_num = 0
    for d in reversed(common_dates):
        a, b, c, dd = sma_20[d], sma_60[d], sma_120[d], sma_240[d]
        if a and b and c and dd and a > b > c > dd:
            day_num += 1
        else:
            break
        if day_num == 3:
            break
    return 1 if day_num == 3 else 0


def _compute_ema_bull(
    ema_3: Dict[str, float], ema_5: Dict[str, float],
    ema_8: Dict[str, float], ema_13: Dict[str, float],
) -> int:
    """
    PHP Indicators_EMA_Bull (line 19449-19473):
    最新日 EMA3 > EMA5 > EMA8 > EMA13 → 1, 否則 0
    """
    common_dates = sorted(set(ema_3) & set(ema_5) & set(ema_8) & set(ema_13))
    if not common_dates:
        return 0
    d = common_dates[-1]
    a, b, c, dd = ema_3[d], ema_5[d], ema_8[d], ema_13[d]
    if a and b and c and dd and a > b > c > dd:
        return 1
    return 0


def _compute_golden_cross_20_60(
    sma_20: Dict[str, float], sma_60: Dict[str, float],
) -> int:
    """
    PHP Indicators_SMA_GoldenCross_20MAto60MA_3D (line 24872-24888):
    近3天內，SMA20 從下方穿越 SMA60 → 1, 否則 0
    """
    common_dates = sorted(set(sma_20) & set(sma_60))
    if len(common_dates) < 4:
        return 0
    for i in range(len(common_dates) - 1, max(len(common_dates) - 4, 0), -1):
        now_d = common_dates[i]
        prev_d = common_dates[i - 1]
        if (sma_20[now_d] >= sma_60[now_d] and sma_20[prev_d] < sma_60[prev_d]):
            return 1
    return 0


# ──────────────────────────────────────────────
# 周轉率 (TradingTurnoverRate)
# ──────────────────────────────────────────────

def _compute_turnover_rate(
    data: List[Dict],
    shares_map: Dict[str, float],
    days: int = 1,
) -> Dict[str, float]:
    """
    PHP TradingTurnoverRate_1D/3D (line 19643-19675):
    value = sum(Volume[last N days]) / SharesIssued / N × 100

    PHP: a_data=DailyTradingShares, b_data=NumberOfSharesIssued
    For each date, find the closest SharesIssued value >= that date.
    If none, fallback to the latest available.
    """
    result: Dict[str, float] = {}
    if not shares_map:
        return result
    sorted_shares_dates = sorted(shares_map.keys())
    for i in range(days - 1, len(data)):
        vol_sum = sum(data[j]['volume'] for j in range(i - days + 1, i + 1))
        if vol_sum <= 0:
            continue
        ds = data[i]['_date_str']
        # PHP: find b_date >= a_date, take the min of those
        shares_val = None
        for sd in sorted_shares_dates:
            if sd >= ds:
                shares_val = shares_map[sd]
                break
        # fallback: use latest available
        if shares_val is None and sorted_shares_dates:
            shares_val = shares_map[sorted_shares_dates[-1]]
        if shares_val and shares_val > 0:
            result[ds] = vol_sum / shares_val / days * 100
    return result




# ──────────────────────────────────────────────
# 每小時均量 (AvgTradingShares PerHour)
# ──────────────────────────────────────────────

def _compute_avg_trading_shares_per_hour(data: List[Dict], days: int) -> Optional[float]:
    """
    PHP AverageTradingShares_5D/10D_PerHour (line 19567-19586):
    avg(Volume[last N days]) / 4.5 / 1000

    4.5 = 美股交易小時數 (9:30-16:00 = 6.5h, PHP 用 4.5，遵循 PHP 邏輯)
    """
    if len(data) < days:
        return None
    recent = data[-days:]
    vols = [r['volume'] for r in recent if r['volume'] > 0]
    if not vols:
        return None
    return sum(vols) / len(vols) / 4.5 / 1000


def _compute_recent_5_10d_avg_shares(data: List[Dict]) -> Optional[float]:
    """
    PHP Recent5to10Days_AverageTradingShares_PerHour (line 19588-19595):
    value = (AvgTradingShares_5D_PerHour + AvgTradingShares_10D_PerHour) / 2
    """
    a = _compute_avg_trading_shares_per_hour(data, 5)
    b = _compute_avg_trading_shares_per_hour(data, 10)
    if a is not None and b is not None:
        return (a + b) / 2
    return None


# ──────────────────────────────────────────────
# 大股東持股比 (MajorShareHolder)
# ──────────────────────────────────────────────

def _compute_major_holder_pct(data: List[Dict]) -> Dict[str, float]:
    """
    PHP MajorShareHolder_TotalShares_Month (line 23636-23700):
    source = [TotalNumberOfSharesActuallyIssued, SharesActuallyHeldByMajorShareholders...]
    value = SharesHeld / TotalShares × 100

    ua-gidp: 此數據需要從 S&P 的 insider/institutional holdings 取得。
    由於目前 S&P get_pricing_info 不直接提供此數據，
    回傳空 dict，待數據源接入後補充。
    """
    return {}


# ──────────────────────────────────────────────
# Public API
# ──────────────────────────────────────────────

async def get_technical_indicators(
    stock_code: str,
    metrics: List[str],
    currency: str,
    start_date: str,
    end_date: str,
) -> Dict[str, Any]:
    """技術指標主入口"""
    start_time = time.perf_counter()
    _validate_currency(currency)

    requested = list(dict.fromkeys(metrics))
    invalid = set(requested) - TECHNICAL_ALLOWED
    if invalid:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f'Invalid metrics: {invalid}')

    # ── 1. 擴展日期範圍以取得足夠歷史數據供 SMA/EMA 初始化 ──
    # 最大窗口 240 天 → 需額外約 350 個日曆天 (含假日)
    try:
        dt_start = datetime.strptime(start_date, '%m/%d/%Y')
    except Exception:
        dt_start = datetime.strptime(start_date, '%Y-%m-%d')
    buffer_days = 400  # 240 交易日 ≈ 350 日曆天 + 安全邊際
    fetch_start = (dt_start - timedelta(days=buffer_days)).strftime('%m/%d/%Y')

    # ── 2. 取得日頻率數據 + 股數 (if needed) ──
    needs_turnover_fetch = bool({'turnover_rate_1d', 'turnover_rate_3d'} & set(requested))
    try:
        tasks_fetch = [_fetch_daily_data(stock_code, currency, fetch_start, end_date)]
        if needs_turnover_fetch:
            tasks_fetch.append(_fetch_shares_outstanding_daily(
                stock_code, currency, fetch_start, end_date))
        fetch_results = await asyncio.gather(*tasks_fetch, return_exceptions=True)
        daily_data = fetch_results[0] if not isinstance(fetch_results[0], BaseException) else []
        shares_outstanding_map: Dict[str, float] = {}
        if needs_turnover_fetch and len(fetch_results) > 1 and not isinstance(fetch_results[1], BaseException):
            shares_outstanding_map = fetch_results[1]
    except HTTPException:
        raise
    except Exception as e:
        await _logger.log_and_raise(e, error_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    if not daily_data:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail='No daily data found')

    # ── 3. 分析需求 & 設定依賴 ──
    needs_sma: set = set()
    needs_ema: set = set()
    needs_change = False
    needs_change_pct = False
    needs_avg_price = False
    needs_bias = False
    needs_macd = False  # any of dif/dem/macd_histogram
    needs_rsv = False
    needs_kd = False
    needs_stockted = False
    needs_wd_md = False
    bias_tm_ema_periods: set = set()  # 5, 10, 20, 60
    # ── NEW: 新指標 flags ──
    n_month_returns: Dict[int, bool] = {}  # {1: True, 3: True, ...}
    needs_monthly = False
    monthly_sma_windows: set = set()
    needs_monthly_change = False
    needs_monthly_change_pct = False
    needs_price_to_stockted: set = set()  # {'tu', 'td', 'tm'}
    needs_sma_bull = False
    needs_ema_bull = False
    needs_golden_cross = False
    needs_turnover: set = set()  # {1, 3}

    needs_avg_shares_latest = False
    needs_major_holder = False

    req_set = set(requested)

    for m in requested:
        if m.startswith('sma_') and m.endswith('d'):
            n = int(m.replace('sma_', '').replace('d', ''))
            needs_sma.add(n)
        elif m.startswith('ema_') and m.endswith('d'):
            n = int(m.replace('ema_', '').replace('d', ''))
            needs_ema.add(n)
            needs_sma.add(n)
        elif m == 'daily_price_change':
            needs_change = True
        elif m == 'daily_price_change_pct':
            needs_change_pct = True
        elif m == 'avg_trading_price':
            needs_avg_price = True
        elif m == 'bias_60d':
            needs_bias = True
            needs_sma.add(60)
        elif m in ('dif_12_26', 'dif_sma_9d', 'dem_9', 'macd_histogram'):
            needs_macd = True
        elif m == 'rsv':
            needs_rsv = True
        elif m in ('kvalue_9d', 'dvalue_9d'):
            needs_kd = True
            needs_rsv = True
        elif m in ('tu_line', 'td_line', 'tm_line'):
            needs_stockted = True
            needs_avg_price = True
        elif m in ('wd_line', 'md_line'):
            needs_wd_md = True
        elif m.startswith('bias_tm_') and m.endswith('ema'):
            period_str = m.replace('bias_tm_', '').replace('ema', '')
            bias_tm_ema_periods.add(int(period_str))
            needs_stockted = True
            needs_avg_price = True
        # ── NEW metrics ──
        elif m.startswith('price_change_pct_') and m.endswith('m'):
            mo = m.replace('price_change_pct_', '').replace('m', '')
            n_month_returns[int(mo)] = True

        elif m.startswith('sma_') and m.endswith('_monthly'):
            needs_monthly = True
            n = int(m.replace('sma_', '').replace('m_monthly', ''))
            monthly_sma_windows.add(n)
        elif m == 'price_change_monthly':
            needs_monthly = True
            needs_monthly_change = True
        elif m == 'price_change_pct_monthly':
            needs_monthly = True
            needs_monthly_change_pct = True
        elif m in ('price_to_tu_yesterday', 'price_to_td_yesterday', 'price_to_tm_yesterday'):
            line_t = m.replace('price_to_', '').replace('_yesterday', '')
            needs_price_to_stockted.add(line_t)
            needs_stockted = True
            needs_avg_price = True
        elif m == 'sma_bull':
            needs_sma_bull = True
            for n in (20, 60, 120, 240):
                needs_sma.add(n)
        elif m == 'ema_bull':
            needs_ema_bull = True
            for n in (3, 5, 8, 13):
                needs_ema.add(n)
                needs_sma.add(n)
        elif m == 'sma_golden_cross_20_60':
            needs_golden_cross = True
            needs_sma.add(20)
            needs_sma.add(60)
        elif m in ('turnover_rate_1d', 'turnover_rate_3d'):
            d = 3 if '3d' in m else 1
            needs_turnover.add(d)

        elif m == 'avg_trading_shares_5_10d':
            needs_avg_shares_latest = True

    # MACD 依賴鏈
    if needs_macd:
        needs_ema.add(12)
        needs_ema.add(26)
        needs_sma.add(12)
        needs_sma.add(26)

    # BIAS_TM_EMA 依賴
    for p in bias_tm_ema_periods:
        needs_ema.add(p)
        needs_sma.add(p)

    # ── 4. 計算 SMA ──
    sma_results: Dict[int, Dict[str, float]] = {}
    for n in needs_sma:
        sma_results[n] = _compute_sma(daily_data, n)

    # ── 5. 計算 EMA ──
    ema_results: Dict[int, Dict[str, float]] = {}
    for n in needs_ema:
        ema_results[n] = _compute_ema(daily_data, n, sma_results.get(n, {}))

    # ── 6. 計算 Price Change ──
    change_map: Dict[str, float] = {}
    change_pct_map: Dict[str, float] = {}
    if needs_change:
        change_map = _compute_price_change(daily_data)
    if needs_change_pct:
        change_pct_map = _compute_price_change_pct(daily_data)

    # ── 7. 計算 Avg Trading Price ──
    avg_price_map: Dict[str, float] = {}
    if needs_avg_price:
        avg_price_map = _compute_avg_trading_price(daily_data)

    # ── 8. 計算 BIAS_60D (scalar) ──
    bias_val: Optional[float] = None
    if needs_bias:
        bias_val = _compute_bias(daily_data, sma_results.get(60, {}))

    # ── 9. 計算 MACD 系列 ──
    dif_map: Dict[str, float] = {}
    dif_sma_map: Dict[str, float] = {}
    dem_map: Dict[str, float] = {}
    macd_hist_map: Dict[str, float] = {}
    if needs_macd:
        dif_map = _compute_dif(ema_results.get(12, {}), ema_results.get(26, {}))
        dif_sma_map = _compute_dif_sma_9d(dif_map)
        dem_map = _compute_dem_9(dif_map, dif_sma_map)
        macd_hist_map = _compute_macd_histogram(dem_map, dif_map)

    # ── 10. 計算 KD 系列 ──
    rsv_map: Dict[str, float] = {}
    k_map: Dict[str, float] = {}
    d_map: Dict[str, float] = {}
    if needs_rsv:
        rsv_map = _compute_rsv(daily_data, period=9)
    if needs_kd:
        k_map = _compute_kvalue(rsv_map)
        d_map = _compute_dvalue(k_map)

    # ── 11. 計算 StockTed TU/TD/TM 系列 ──
    stockted: Dict[str, Dict[str, float]] = {'tu': {}, 'td': {}, 'tm': {}}
    if needs_stockted:
        stockted = _compute_stockted_lines(daily_data, avg_price_map)

    # ── 12. 計算 StockTed WD/MD 系列 ──
    wd_md: Dict[str, Dict[str, float]] = {'wd': {}, 'md': {}}
    if needs_wd_md:
        wd_md = _compute_wd_md_lines(daily_data)

    # ── 13. 計算 BIAS_TM_EMA 系列 ──
    bias_tm_results: Dict[int, Optional[float]] = {}
    if bias_tm_ema_periods:
        tm_map = stockted.get('tm', {})
        for p in bias_tm_ema_periods:
            bias_tm_results[p] = _compute_bias_tm_ema(tm_map, ema_results.get(p, {}))

    # ── 14. 計算 N月報酬率 (scalar) ──
    n_month_scalars: Dict[int, Optional[float]] = {}
    for mo in n_month_returns:
        n_month_scalars[mo] = _compute_n_month_return(daily_data, mo)

    # ── 15. 計算月數據 ──
    monthly_data: List[Dict] = []
    if needs_monthly:
        monthly_data = _compute_monthly_close(daily_data)

    # ── 16. 計算月線均線 ──
    monthly_sma_results: Dict[int, Dict[str, float]] = {}
    for n in monthly_sma_windows:
        monthly_sma_results[n] = _compute_monthly_sma(monthly_data, n)

    # ── 17. 計算月度漲跌/漲跌幅 ──
    monthly_chg_map: Dict[str, float] = {}
    monthly_chg_pct_map: Dict[str, float] = {}
    if needs_monthly_change:
        monthly_chg_map = _compute_monthly_price_change(monthly_data)
    if needs_monthly_change_pct:
        monthly_chg_pct_map = _compute_monthly_price_change_pct(monthly_data)

    # ── 18. 計算防守線距離 ──
    price_to_stockted_results: Dict[str, Optional[float]] = {}
    for lt in needs_price_to_stockted:
        price_to_stockted_results[lt] = _compute_price_to_stockted(
            daily_data, stockted.get(lt, {}), lt
        )

    # ── 19. 計算均線排列/交叉 ──
    sma_bull_val: Optional[int] = None
    ema_bull_val: Optional[int] = None
    golden_cross_val: Optional[int] = None
    if needs_sma_bull:
        sma_bull_val = _compute_sma_bull(
            sma_results.get(20, {}), sma_results.get(60, {}),
            sma_results.get(120, {}), sma_results.get(240, {}),
        )
    if needs_ema_bull:
        ema_bull_val = _compute_ema_bull(
            ema_results.get(3, {}), ema_results.get(5, {}),
            ema_results.get(8, {}), ema_results.get(13, {}),
        )
    if needs_golden_cross:
        golden_cross_val = _compute_golden_cross_20_60(
            sma_results.get(20, {}), sma_results.get(60, {}),
        )

    # ── 20. 計算周轉率 ──
    turnover_maps: Dict[int, Dict[str, float]] = {}
    for d in needs_turnover:
        turnover_maps[d] = _compute_turnover_rate(daily_data, shares_outstanding_map, d)

    # [REMOVED] Beta — 台股專屬指標 (source: DailyCloseIndex_Percent from cronjob DB), 不在 S&P pipeline 中計算

    # ── 22. 計算每小時均量 ──
    avg_shares_5_10d: Optional[float] = None
    if needs_avg_shares_latest:
        avg_shares_5_10d = _compute_recent_5_10d_avg_shares(daily_data)

    # ── 23. 大股東持股 (placeholder) ──
    major_holder_map: Dict[str, float] = {}
    if needs_major_holder:
        major_holder_map = _compute_major_holder_pct(daily_data)

    # ── 24. 組裝輸出 (僅輸出 start_date 之後的數據) ──
    # 找出最新日期 — PHP scalar 指標只在最新日期輸出一筆
    latest_date = daily_data[-1]['_date_str'] if daily_data else ''

    data: List[Dict[str, Any]] = []
    for r in daily_data:
        if r['datetime'] < dt_start:
            continue

        ds = r['_date_str']
        is_latest = (ds == latest_date)
        out: Dict[str, Any] = {
            'identifier': r['identifier'],
            'date': ds,
        }
        has_ts = False  # 這筆 row 是否有 timeseries 資料

        for m in requested:
            if m == 'daily_close':
                out[m] = str(r['close']); has_ts = True
            elif m.startswith('sma_') and m.endswith('d'):
                n = int(m.replace('sma_', '').replace('d', ''))
                v = sma_results.get(n, {}).get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            elif m.startswith('ema_') and m.endswith('d'):
                n = int(m.replace('ema_', '').replace('d', ''))
                v = ema_results.get(n, {}).get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            elif m == 'daily_price_change':
                v = change_map.get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            elif m == 'daily_price_change_pct':
                v = change_pct_map.get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            elif m == 'avg_trading_price':
                v = avg_price_map.get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            # ── MACD ──
            elif m == 'dif_12_26':
                v = dif_map.get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            elif m == 'dif_sma_9d':
                v = dif_sma_map.get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            elif m == 'dem_9':
                v = dem_map.get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            elif m == 'macd_histogram':
                v = macd_hist_map.get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            # ── KD ──
            elif m == 'rsv':
                v = rsv_map.get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            elif m == 'kvalue_9d':
                v = k_map.get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            elif m == 'dvalue_9d':
                v = d_map.get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            # ── StockTed TU/TD/TM ──
            elif m == 'tu_line':
                v = stockted['tu'].get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            elif m == 'td_line':
                v = stockted['td'].get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            elif m == 'tm_line':
                v = stockted['tm'].get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            # ── StockTed WD/MD ──
            elif m == 'wd_line':
                v = wd_md['wd'].get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            elif m == 'md_line':
                v = wd_md['md'].get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            # ── 周轉率 ──
            elif m == 'turnover_rate_1d':
                v = turnover_maps.get(1, {}).get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            elif m == 'turnover_rate_3d':
                v = turnover_maps.get(3, {}).get(ds)
                out[m] = str(v) if v is not None else None; has_ts = True
            # ── 以下為 PHP scalar 指標，只在最新日期輸出 ──
            elif is_latest:
                if m == 'bias_60d':
                    out[m] = str(bias_val) if bias_val is not None else None
                elif m.startswith('bias_tm_') and m.endswith('ema'):
                    p = int(m.replace('bias_tm_', '').replace('ema', ''))
                    v = bias_tm_results.get(p)
                    out[m] = str(v) if v is not None else None
                elif m.startswith('price_change_pct_') and m.endswith('m'):
                    mo = int(m.replace('price_change_pct_', '').replace('m', ''))
                    v = n_month_scalars.get(mo)
                    out[m] = str(v) if v is not None else None
                elif m.startswith('price_to_') and m.endswith('_yesterday'):
                    lt = m.replace('price_to_', '').replace('_yesterday', '')
                    v = price_to_stockted_results.get(lt)
                    out[m] = str(v) if v is not None else None
                elif m == 'sma_bull':
                    out[m] = str(sma_bull_val) if sma_bull_val is not None else None
                elif m == 'ema_bull':
                    out[m] = str(ema_bull_val) if ema_bull_val is not None else None
                elif m == 'sma_golden_cross_20_60':
                    out[m] = str(golden_cross_val) if golden_cross_val is not None else None

                elif m == 'avg_trading_shares_5_10d':
                    out[m] = str(avg_shares_5_10d) if avg_shares_5_10d is not None else None
            # ── 月度 (skip, handled below) ──
            elif m.startswith('sma_') and m.endswith('_monthly'):
                pass
            elif m in ('price_change_monthly', 'price_change_pct_monthly'):
                pass

        # 純 scalar 查詢時，非最新日期的 row 只有 identifier+date，跳過不輸出
        if has_ts or is_latest:
            data.append(out)

    # ── 25. 追加月度數據 (monthly SMA / 漲跌) ──
    monthly_metrics = [m for m in requested if m in (
        'sma_5m_monthly', 'sma_20m_monthly', 'sma_60m_monthly',
        'price_change_monthly', 'price_change_pct_monthly',
    )]
    if monthly_metrics and monthly_data:
        for mr in monthly_data:
            ym = mr['_date_str']
            out_m: Dict[str, Any] = {
                'identifier': daily_data[0]['identifier'] if daily_data else '',
                'date': ym,
            }
            for m in monthly_metrics:
                if m.startswith('sma_') and m.endswith('_monthly'):
                    n = int(m.replace('sma_', '').replace('m_monthly', ''))
                    v = monthly_sma_results.get(n, {}).get(ym)
                    out_m[m] = str(v) if v is not None else None
                elif m == 'price_change_monthly':
                    v = monthly_chg_map.get(ym)
                    out_m[m] = str(v) if v is not None else None
                elif m == 'price_change_pct_monthly':
                    v = monthly_chg_pct_map.get(ym)
                    out_m[m] = str(v) if v is not None else None
            data.append(out_m)

    return {
        'success': True,
        'message': f'Technical indicators retrieved from {start_date} to {end_date}',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': data,
    }

