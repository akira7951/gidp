from __future__ import annotations
from fastapi import HTTPException, status
from typing import List, Dict, Any, Set, Optional
from datetime import datetime, timedelta, date
import time, asyncio
import statistics as _statistics

from app.utils.error_logger import ErrorLogger
from app.adapters.spgmi_client import SPGMIClient

_logger = ErrorLogger(service_name='market_valuation')
_client = SPGMIClient()

_INVALID_TOKENS = ('Data Unavailable', 'Not Entitled', 'Invalid Identifier')
_SUPPORTED_CURRENCIES = frozenset({
    'USD','EUR','JPY','GBP','CNY','HKD','TWD',
    'KRW','AUD','CAD','CHF','SGD','INR','BRL','MXN',
})
_JOIN_KEY = 'IQ_PERIODDATE'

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

def _validate_currency(currency: str):
    if currency not in _SUPPORTED_CURRENCIES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f'Unsupported currency: {currency}')


# ── Valuation Config ──

# 合併的 metrics (DAILY 模式只支援 pe/pb；MONTHLY 模式支援全部)
VALUATION_DAILY_METRICS = frozenset({'pe_trailing_4q', 'pb_current_q'})
VALUATION_MONTHLY_METRICS = frozenset({
    'pe_trailing_4q', 'pb_current_q',
    'pb_avg', 'book_value_month', 'psr_month',
    'pe_trailing_4q_avg', 'pe_trailing_4q_1std',
    'eps_month',
})
VALUATION_ALL_METRICS = VALUATION_DAILY_METRICS | VALUATION_MONTHLY_METRICS

# ── Quarterly data fetch (self-contained) ──

async def _fetch_quarterly_financials(
    stock_code: str, mnemonics: Set[str], currency: str, period_type: str
) -> List[Dict[str, Any]]:
    """取得季度財報數據 (使用 get_financials_historical)"""
    raw = await _client.request('get_financials_historical', {
        'identifiers': [stock_code],
        'mnemonics': list(mnemonics),
        'properties': {
            'currencyId': currency,
            'currencyConversionModeId': 'HISTORICAL',
            'periodType': period_type,
        },
    })
    if not raw:
        return []
    return [{k: _clean(v) for k, v in row.items()} for row in raw]


# ── Main Function ──

async def get_extended_valuation(
    stock_code: str, metrics: List[str], currency: str,
    start_date: str, end_date: str,
    frequency: str = 'MONTHLY',
) -> Dict[str, Any]:
    """
    延伸估值分析 — 日股價 + 季度財報，計算 PE/PB/河流圖/BV月/PSR月

    frequency:
      - 'DAILY': 每日一筆 PE/PB (對應 PHP DailyPERTrailing4Q / DailyPBRCurrentQ)
      - 'MONTHLY': 月底取樣 PE/PB + 河流圖 avg/std + PSR/BV (預設)
    """
    start_time = time.perf_counter()
    _validate_currency(currency)

    requested = list(dict.fromkeys(metrics))
    freq_upper = frequency.upper()

    # 根據 frequency 決定允許的 metrics
    allowed = VALUATION_MONTHLY_METRICS if freq_upper == 'MONTHLY' else VALUATION_DAILY_METRICS
    invalid = set(requested) - allowed
    if invalid:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            detail=f'Invalid metrics for frequency={freq_upper}: {invalid}. '
                   f'DAILY supports: {sorted(VALUATION_DAILY_METRICS)}',
        )

    # ---- 1. 並行取數據 ----
    mkt_props = {
        'startDate': start_date, 'endDate': end_date,
        'currencyId': currency, 'frequency': 'Daily',
        'currencyConversionModeId': 'HISTORICAL',
    }
    pricing_t = _client.request('get_pricing_info_time_series', {
        'identifiers': [stock_code], 'properties': mkt_props,
    })
    mkt_info_t = _client.request('get_market_info_time_series', {
        'identifiers': [stock_code], 'properties': mkt_props,
    })

    # 季度財報: EPS_NORM, BASIC_EPS, BV, Revenue, NI (for shares + TTM)
    fin_mnemonics = {
        'IQ_EPS_NORM', 'IQ_BV_SHARE', _JOIN_KEY, 'IQ_CAL_Y', 'IQ_CAL_Q',
    }
    if freq_upper == 'MONTHLY':
        fin_mnemonics |= {
            'IQ_BASIC_EPS_EXCL', 'IQ_TOTAL_REV',
            'IQ_NI_COMPANY', 'IQ_NI_AVAIL_INCL',
        }
    fin_q_t = _fetch_quarterly_financials(stock_code, fin_mnemonics, currency, 'IQ_FQ-39')

    results = await asyncio.gather(pricing_t, mkt_info_t, fin_q_t, return_exceptions=True)

    # ---- 2. 解析日股價 ----
    mkt_raw: List[Dict] = []
    for res in results[:2]:
        if isinstance(res, list):
            mkt_raw.extend(res)
        elif isinstance(res, dict) and 'data' in res:
            mkt_raw.extend(res['data'])

    daily: Dict[str, Dict] = {}
    for row in mkt_raw:
        ds = row.get('date') or row.get('pricingDate') or row.get('asOfDate')
        dt = _parse_date(ds)
        if dt.year <= 1:
            continue
        dk = dt.strftime('%Y-%m-%d')
        daily.setdefault(dk, {'datetime': dt}).update(row)

    # ---- 3. 解析季度財報 → TTM EPS + BV (+ Revenue/Shares for MONTHLY) ----
    fin_q_res = results[2]
    fin_dict: Dict[tuple, Dict] = {}
    fin_sorted: List[tuple] = []

    if isinstance(fin_q_res, list):
        fin_q_res.sort(key=lambda x: _parse_date(x.get(_JOIN_KEY, '')))
        for i, r in enumerate(fin_q_res):
            y = r.get('IQ_CAL_Y')
            q = r.get('IQ_CAL_Q')
            if y is None or q is None:
                continue
            try:
                yi = int(str(y).replace('Q', '').strip())
                qi = int(str(q).replace('Q', '').strip())
            except Exception:
                continue

            bv = _to_f(r.get('IQ_BV_SHARE'))
            norm_ttm = _to_f(r.get('IQ_EPS_NORM'))
            if i >= 3:
                for j in range(1, 4):
                    norm_ttm += _to_f(fin_q_res[i - j].get('IQ_EPS_NORM'))

            fi_entry: Dict[str, Any] = {'bv': bv, 'eps_norm_ttm': norm_ttm}

            # MONTHLY 模式需要更多欄位
            if freq_upper == 'MONTHLY':
                basic_ttm = _to_f(r.get('IQ_BASIC_EPS_EXCL'))
                rev_ttm = _to_f(r.get('IQ_TOTAL_REV'))
                if i >= 3:
                    for j in range(1, 4):
                        basic_ttm += _to_f(fin_q_res[i - j].get('IQ_BASIC_EPS_EXCL'))
                        rev_ttm += _to_f(fin_q_res[i - j].get('IQ_TOTAL_REV'))
                ni_c = _to_f(r.get('IQ_NI_COMPANY')) if r.get('IQ_NI_COMPANY') is not None else _to_f(r.get('IQ_NI_AVAIL_INCL'))
                eps_v = _to_f(r.get('IQ_BASIC_EPS_EXCL'))
                shares = _safe_div(ni_c, eps_v) if abs(eps_v) >= 1e-6 else 0.0
                fi_entry.update({
                    'basic_eps_ttm': basic_ttm,
                    'rev_ttm': rev_ttm,
                    'shares': shares,
                })

            fin_dict[(yi, qi)] = fi_entry
            pd = _parse_date(r.get(_JOIN_KEY, ''))
            fin_sorted.append((pd, fi_entry))

    fin_sorted.sort(key=lambda x: x[0])

    # ---- 4. 每日 PE / PB ----
    daily_pe: Dict[str, float] = {}
    daily_pb: Dict[str, float] = {}
    last_fi: Dict = {}
    for dk in sorted(daily.keys()):
        mr = daily[dk]
        dt = mr['datetime']
        for pd, fi in reversed(fin_sorted):
            if pd <= dt:
                last_fi = fi
                break
        if not last_fi:
            continue
        adj = _to_f(mr.get('IQ_CLOSEPRICE_ADJ') or mr.get('IQ_CLOSEPRICE'))
        if adj <= 0:
            continue
        eps_ttm = last_fi.get('eps_norm_ttm', 0.0)
        bv = last_fi.get('bv', 0.0)
        if abs(eps_ttm) >= 1e-6:
            daily_pe[dk] = adj / eps_ttm
        if abs(bv) >= 1e-6:
            daily_pb[dk] = adj / bv

    # ════════════════════════════════════════════════
    # DAILY 模式：直接輸出每日 PE/PB
    # ════════════════════════════════════════════════
    if freq_upper == 'DAILY':
        data: List[Dict[str, Any]] = []
        for dk in sorted(daily.keys()):
            mr = daily[dk]
            dt = mr['datetime']
            for pd, fi in reversed(fin_sorted):
                if pd <= dt:
                    last_fi = fi
                    break
            if not last_fi:
                continue
            adj = _to_f(mr.get('IQ_CLOSEPRICE_ADJ') or mr.get('IQ_CLOSEPRICE'))
            if adj <= 0:
                continue
            pe_val = daily_pe.get(dk)
            pb_val = daily_pb.get(dk)
            out: Dict[str, Any] = {'date': dk}
            for m in requested:
                if m == 'pe_trailing_4q':
                    out[m] = str(pe_val) if pe_val is not None else None
                elif m == 'pb_current_q':
                    out[m] = str(pb_val) if pb_val is not None else None
            data.append(out)

        return {
            'success': True,
            'message': f'Daily valuation retrieved from {start_date} to {end_date}',
            'elapsed_seconds': round(time.perf_counter() - start_time, 3),
            'data': data,
        }

    # ════════════════════════════════════════════════
    # MONTHLY 模式：月底取樣 + 河流圖統計
    # ════════════════════════════════════════════════

    # ---- 5. 月底取樣 ----
    monthly: Dict[str, Dict] = {}
    for dk in sorted(daily.keys()):
        mr = daily[dk]
        dt = mr['datetime']
        ym = dt.strftime('%Y-%m')
        if ym not in monthly or dt > monthly[ym]['datetime']:
            monthly[ym] = {**mr, 'date': dk}

    # ---- 6. PE 統計值 (河流圖) ----
    all_daily_pe_values = [v for v in daily_pe.values() if v is not None]
    pe_avg = _statistics.mean(all_daily_pe_values) if all_daily_pe_values else 0.0
    pe_std = _statistics.pstdev(all_daily_pe_values) if len(all_daily_pe_values) >= 2 else 0.0
    pe_neg1std = pe_avg - pe_std

    # PER_Trimmean_3Y: 近3年每日PE去極端20%均值
    three_years_ago_date = (datetime.now() - timedelta(days=3 * 365)).strftime('%Y-%m-%d')
    pe_3y_daily = sorted([v for dk, v in daily_pe.items() if dk >= three_years_ago_date and v is not None])
    trimmean_val = 0.0
    if pe_3y_daily:
        n = len(pe_3y_daily)
        trim_num = int(n * 0.2) // 2
        compute_num = n - trim_num * 2
        trimmed = pe_3y_daily[trim_num:trim_num + compute_num] if compute_num > 0 else pe_3y_daily
        trimmean_val = sum(trimmed) / len(trimmed) if trimmed else 0.0

    # PB 均值: 近10年日PB均值
    _cutoff_year = date.today().year - 10
    all_pb_values = [v for dk, v in daily_pb.items() if v > 0 and int(dk[:4]) > _cutoff_year]
    pb_avg_val = _statistics.mean(all_pb_values) if all_pb_values else 0.0

    # ---- 7. 組裝輸出 (月頻率) ----
    data = []
    for ym in sorted(monthly.keys()):
        mr = monthly[ym]
        dk = mr['date']
        dt = mr['datetime']
        fi = {}
        for pd, fd in reversed(fin_sorted):
            if pd <= dt:
                fi = fd
                break
        adj_close = _to_f(mr.get('IQ_CLOSEPRICE_ADJ') or mr.get('IQ_CLOSEPRICE'))
        pe_val = daily_pe.get(dk)
        pb_val = daily_pb.get(dk)

        # BookValue_Month: Close / PBR
        bv_month_val = None
        if pb_val and abs(pb_val) >= 1e-6 and adj_close > 0:
            bv_month_val = adj_close / pb_val

        # PSR_Month: Close / (RevenueTTM / Shares)
        psr_val = None
        if fi and adj_close > 0:
            rev_ttm = fi.get('rev_ttm', 0.0)
            shares = fi.get('shares', 0.0)
            if abs(shares) > 1e-9 and abs(rev_ttm) > 1e-9:
                rev_per_share = rev_ttm / shares
                if abs(rev_per_share) >= 1e-9:
                    psr_val = adj_close / rev_per_share

        # EPS_Month: Close / PE; fallback to BasicEPS_TTM
        eps_month_val = None
        if pe_val and abs(pe_val) >= 1e-6 and adj_close > 0:
            eps_month_val = adj_close / pe_val
        elif fi.get('basic_eps_ttm') and abs(fi['basic_eps_ttm']) >= 1e-6:
            eps_month_val = fi['basic_eps_ttm']

        out: Dict[str, Any] = {'date': dk}
        for m in requested:
            if m == 'pb_avg':
                out[m] = str(pb_avg_val) if pb_avg_val else None
            elif m == 'book_value_month':
                out[m] = str(bv_month_val) if bv_month_val is not None else None
            elif m == 'psr_month':
                out[m] = str(psr_val) if psr_val is not None else None
            elif m == 'pe_trailing_4q':
                out[m] = str(pe_val) if pe_val is not None else None
            elif m == 'pb_current_q':
                out[m] = str(pb_val) if pb_val is not None else None
            elif m == 'pe_trailing_4q_avg':
                out[m] = str(trimmean_val) if trimmean_val else None
            elif m == 'pe_trailing_4q_1std':
                out[m] = str(pe_neg1std) if pe_neg1std else None
            elif m == 'eps_month':
                out[m] = str(eps_month_val) if eps_month_val is not None else None
        data.append(out)

    return {
        'success': True,
        'message': f'Extended valuation retrieved from {start_date} to {end_date} (frequency={freq_upper})',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': data,
    }
