from __future__ import annotations
from fastapi import HTTPException, status
from typing import List, Dict, Any
from datetime import datetime, timedelta
import time, asyncio

from app.api.services.sp_financials_service import (
    _to_f, _safe_div, _parse_date, _clean, _validate_currency,
    _execute_report, _CALCULATORS, _fetch_chunked, _client,
    _JOIN_KEY, _logger,
)
from app.api.services.sp_financials_config import (
    META_MAP, REPORT_REGISTRY, ReportConfig,
)

# ── 指標排名 / N季N年新高低 / 成長信號 (scalar) ──
INDICATOR_SIGNALS_METRICS = (
    ('fcf_positive_years_7y',  'CUSTOM_FCF_POS_7Y',            False),
    ('fcf_negative_years_7y',  'CUSTOM_FCF_NEG_7Y',            False),
    ('profit_n_quarter_high',  'CUSTOM_PROFIT_NQ_HIGH',         False),
    ('profit_n_quarter_low',   'CUSTOM_PROFIT_NQ_LOW',          False),
    ('profit_n_year_high',     'CUSTOM_PROFIT_NY_HIGH',         False),
    ('profit_n_year_low',      'CUSTOM_PROFIT_NY_LOW',          False),
    ('revenue_n_month_high',   'CUSTOM_REV_NM_HIGH',            False),
    ('revenue_n_month_low',    'CUSTOM_REV_NM_LOW',             False),
    ('revenue_n_year_high',    'CUSTOM_REV_NY_HIGH',             False),
    ('revenue_n_year_low',     'CUSTOM_REV_NY_LOW',              False),
    ('revenue_ranking_n_month', 'CUSTOM_REV_RANKING_NM',          False),
    ('record_high_monthly_rev', 'CUSTOM_RECORD_HIGH_MONTHLY_REV', False),
    ('zero_growth_buy_point',  'CUSTOM_ZG_BUY_POINT',            False),
    ('zero_growth_sell_point', 'CUSTOM_ZG_SELL_POINT',           False),
    ('peg_5y_cagr',            'CUSTOM_PEG_5Y_CAGR',             False),
    ('eps_trailing_4q',        'CUSTOM_EPS_TRAILING_4Q',          False),
)
INDICATOR_SIGNALS_DEPS = frozenset({
    'IQ_TOTAL_REV', 'IQ_OPER_INC', 'IQ_NI_COMPANY', 'IQ_NI_AVAIL_INCL',
    'IQ_CASH_OPER', 'IQ_CASH_INVEST',
    'IQ_DIV_SHARE',
    'IQ_EPS_NORM',
})

# ── StockSardine Rating 評分系統 (季度時序) ──
RATING_SIGNALS_METRICS = (
    ('rating_growth_op_margin',    'CUSTOM_RATING_GROWTH_OP_MARGIN',    False),
    ('rating_growth',              'CUSTOM_RATING_GROWTH',              False),
    ('rating_roe',                 'CUSTOM_RATING_ROE',                 False),
    ('rating_ocf',                 'CUSTOM_RATING_OCF',                 False),
    ('rating_icr',                 'CUSTOM_RATING_ICR',                 False),
    ('rating_op_pct',              'CUSTOM_RATING_OP_PCT',              False),
    ('rating_payout',              'CUSTOM_RATING_PAYOUT',              False),
    ('rating_growth_combo',        'CUSTOM_RATING_GROWTH_COMBO',        False),
    ('rating_profitability_combo', 'CUSTOM_RATING_PROFITABILITY_COMBO', False),
    ('rating_cashflow_combo',      'CUSTOM_RATING_CASHFLOW_COMBO',      False),
    ('rating_quality_combo',       'CUSTOM_RATING_QUALITY_COMBO',       False),
    ('num_growth_ext',             'CUSTOM_NUM_GROWTH_EXT',             False),
    ('lynch_st_growth_momentum', 'CUSTOM_LYNCH_ST_GROWTH',          False),
    ('lynch_market_prospect',   'CUSTOM_LYNCH_MKT_PROSPECT',       False),
    ('lynch_lt_growth_momentum', 'CUSTOM_LYNCH_LT_GROWTH',          False),
    ('lynch_exdvd_return',      'CUSTOM_LYNCH_EXDVD',              False),
    ('lynch_competitiveness',   'CUSTOM_LYNCH_COMPETE',            False),
)
RATING_SIGNALS_DEPS = frozenset({
    'IQ_TOTAL_REV', 'IQ_OPER_INC', 'IQ_NI_COMPANY', 'IQ_NI_AVAIL_INCL',
    'IQ_CASH_OPER', 'IQ_CASH_EQUIV',
    'IQ_EBT', 'IQ_EBIT', 'IQ_INTEREST_EXP',
    'IQ_TOTAL_EQUITY', 'IQ_BASIC_EPS_EXCL', 'IQ_DIV_SHARE',
    'IQ_EPS_NORM',
})

# ── 註冊到 REPORT_REGISTRY ──
REPORT_REGISTRY['indicator_signals'] = ReportConfig(INDICATOR_SIGNALS_METRICS, INDICATOR_SIGNALS_DEPS)
REPORT_REGISTRY['rating_signals'] = ReportConfig(RATING_SIGNALS_METRICS, RATING_SIGNALS_DEPS)

# ═══════════════════════════════════════════════════════════════════════════════
# Calculator: Rating Signals (季度時序 — StockSardine Rating + num_growth_ext)
# ═══════════════════════════════════════════════════════════════════════════════
def _calc_rating_signals(data: List[Dict], **kwargs) -> None:
    """
    每筆 row (= 一季) 就地計算 12 個 CUSTOM_RATING_* + CUSTOM_NUM_GROWTH_EXT。
    使用 CQ 季度數據。
    """
    period_type = kwargs.get('period_type', 'CQ')
    n = len(data)
    if n == 0:
        return

    # ── 0. 提取中間數據陣列 ──
    q_oi: List[float] = []
    q_ocf: List[float] = []
    q_ni: List[float] = []
    q_te: List[float] = []
    q_yr: List[int] = []    # calendar year per row
    q_qi: List[int] = []    # calendar quarter per row

    for r in data:
        q_oi.append(_to_f(r.get('IQ_OPER_INC')))
        q_ocf.append(_to_f(r.get('IQ_CASH_OPER')))
        ni = _to_f(r.get('IQ_NI_COMPANY')) if r.get('IQ_NI_COMPANY') is not None else _to_f(r.get('IQ_NI_AVAIL_INCL'))
        q_ni.append(ni)
        q_te.append(_to_f(r.get('IQ_TOTAL_EQUITY')))
        yr_v = r.get('IQ_CAL_Y') or r.get('IQ_CY')
        qi_v = r.get('IQ_CAL_Q') or r.get('IQ_CQ')
        try:
            q_yr.append(int(str(yr_v).replace('Q', '').strip()) if yr_v else 0)
        except Exception:
            q_yr.append(0)
        try:
            q_qi.append(int(str(qi_v).replace('Q', '').strip()) if qi_v else 0)
        except Exception:
            q_qi.append(0)

    # ── 1. 年度 OI / EPS / DIV (從 CQ 彙算，每年取第4季 or 最後一季) ──
    # 用年度彙總取代 FY fetch：遍歷所有 row 取年度值
    yearly_oi: Dict[int, float] = {}
    yearly_eps: Dict[int, float] = {}
    yearly_div: Dict[int, float] = {}
    yearly_pat: Dict[int, float] = {}      # 年度 ProfitLoss (for ProfitLoss_YoY)
    for idx in range(n):
        yr = q_yr[idx]
        if yr == 0:
            continue
        # 年度值：每年的最後出現的季度覆寫 (CQ sorted → Q4 最後)
        yearly_oi[yr] = _to_f(data[idx].get('IQ_OPER_INC'))

    # 需要從 CQ 數據推算年度值：用 4 季加總
    # 先建 per-year quarters map
    yr_q_map: Dict[int, Dict[int, int]] = {}  # {year: {quarter: idx}}
    for idx in range(n):
        yr, qi = q_yr[idx], q_qi[idx]
        if yr > 0 and qi > 0:
            yr_q_map.setdefault(yr, {})[qi] = idx

    # 年度彙總 OI (4季加總, 用於 Growth rating)
    for yr, qs in yr_q_map.items():
        if len(qs) == 4:
            yearly_oi[yr] = sum(q_oi[qs[q]] for q in sorted(qs.keys()))

    # 年度彙總 PAT (4季加總, 用於 num_growth_ext)
    for yr, qs in yr_q_map.items():
        if len(qs) == 4:
            yearly_pat[yr] = sum(q_ni[qs[q]] for q in sorted(qs.keys()))

    # 年度 EPS / DIV (取最後一季的值)
    for idx in range(n):
        yr = q_yr[idx]
        if yr == 0:
            continue
        eps_v = _to_f(data[idx].get('IQ_BASIC_EPS_EXCL'))
        if eps_v != 0.0:
            yearly_eps[yr] = eps_v
        div_v = _to_f(data[idx].get('IQ_DIV_SHARE'))
        if div_v > 0:
            yearly_div.setdefault(yr, 0.0)
            yearly_div[yr] += div_v

    # PayoutRatio 年度
    yearly_payout: Dict[int, float] = {}
    for yr, dv in yearly_div.items():
        pe = yearly_eps.get(yr - 1)
        if pe and abs(pe) >= 1e-9 and abs(dv) >= 1e-9:
            yearly_payout[yr] = (dv / pe) * 100.0

    # ProfitLoss YoY (for num_growth_ext)
    yearly_pat_yoy: Dict[int, float] = {}
    for yr in sorted(yearly_pat.keys()):
        prev = yearly_pat.get(yr - 1)
        curr = yearly_pat.get(yr)
        if prev is not None and prev > 0 and curr is not None and curr > 0:
            yearly_pat_yoy[yr] = (curr - prev) / prev * 100.0

    # ── 2. 每季評分 ──
    temp_pay = None
    for idx in range(n):
        r = data[idx]
        yr_v = q_yr[idx]
        has_cash = r.get('IQ_CASH_EQUIV') is not None

        # 1) Growth_OPMargin: 近4Q OperatingMargin 全正 → 8
        s_opm = 0
        if has_cash and idx >= 3:
            fail = False
            for j in range(4):
                rv = _to_f(data[idx - j].get('IQ_TOTAL_REV'))
                ov = _to_f(data[idx - j].get('IQ_OPER_INC'))
                if rv <= 0 or _safe_div(ov * 100, rv) <= 0:
                    fail = True
                    break
            s_opm = 0 if fail else 8
        r['CUSTOM_RATING_GROWTH_OP_MARGIN'] = str(s_opm)

        # 2) Growth: OP TTM Growth 評分
        s_growth = 0
        if has_cash and idx >= 3:
            ttm_oi = sum(q_oi[idx - 3:idx + 1])
            base_oi = yearly_oi.get(yr_v - 1, 0.0)
            if abs(base_oi) > 1e-9 and abs(ttm_oi) > 1e-9:
                g = (ttm_oi / base_oi - 1.0) * 100.0
                s_growth = 15 if g > 20 else (12 if g > 10 else (10 if g > 0 else 0))
        r['CUSTOM_RATING_GROWTH'] = str(s_growth)

        # 3) ROE: ROE TTM 評分
        s_roe = 0
        if has_cash and idx >= 3:
            roe_ttm = 0.0
            for j in range(4):
                k = idx - j
                te_k = q_te[k]
                te_p = q_te[k - 1] if k > 0 else te_k
                roe_ttm += _safe_div(q_ni[k] * 100, (te_k + te_p) * 0.5)
            s_roe = 32 if roe_ttm > 20 else (24 if roe_ttm > 15 else (20 if roe_ttm > 8 else 0))
        r['CUSTOM_RATING_ROE'] = str(s_roe)

        # 4) OCF: OCF TTM > 0 → 10
        s_ocf = 0
        if has_cash and idx >= 3:
            ocf_ttm = sum(q_ocf[idx - 3:idx + 1])
            s_ocf = 10 if ocf_ttm > 0 else 0
        r['CUSTOM_RATING_OCF'] = str(s_ocf)

        # 5) ICR: 利息保障倍數評分
        s_icr = 0
        if has_cash:
            ebt_v = _to_f(r.get('IQ_EBT'))
            ie_v = _to_f(r.get('IQ_INTEREST_EXP'))
            eb_v = _to_f(r.get('IQ_EBIT'))
            icr_v = 100000.0 if (ebt_v > 0 and abs(ie_v) < 1e-9) else (_safe_div(eb_v, ie_v) if abs(ie_v) >= 1e-9 else 0.0)
            s_icr = 12 if icr_v > 100 else (9 if icr_v > 80 else (6 if icr_v > 40 else 0))
        r['CUSTOM_RATING_ICR'] = str(s_icr)

        # 6) OP%: 營業利益佔稅前淨利評分
        s_opp = 0
        if has_cash:
            ebt_v = _to_f(r.get('IQ_EBT'))
            oi_v = _to_f(r.get('IQ_OPER_INC'))
            pct = _safe_div(oi_v * 100, ebt_v) if abs(ebt_v) > 1e-9 else 0.0
            s_opp = (18 if pct >= 90 else (15 if pct >= 80 else 0)) if pct <= 120 else 0
        r['CUSTOM_RATING_OP_PCT'] = str(s_opp)

        # 7) PayoutRatio: 配息率評分 (carry-forward)
        s_pay = 0
        if has_cash:
            pr_val = yearly_payout.get(yr_v)
            if pr_val is not None:
                s_pay = 5 if pr_val >= 50 else 0
                temp_pay = pr_val
            elif temp_pay is not None and temp_pay >= 50:
                s_pay = 5
        r['CUSTOM_RATING_PAYOUT'] = str(s_pay)

        # ── Combo 評分 ──
        r['CUSTOM_RATING_GROWTH_COMBO'] = str(s_growth)
        r['CUSTOM_RATING_PROFITABILITY_COMBO'] = str(s_opm + s_roe)
        r['CUSTOM_RATING_CASHFLOW_COMBO'] = str(s_ocf)
        r['CUSTOM_RATING_QUALITY_COMBO'] = str(s_icr + s_opp + s_pay)

        # ── num_growth_ext: 近4年淨利正成長次數 ──
        yrs = sorted(yearly_pat_yoy.keys(), reverse=True)[:4]
        num_gx = sum(1 for y in yrs if yearly_pat_yoy.get(y, 0) > 0)
        r['CUSTOM_NUM_GROWTH_EXT'] = str(num_gx)

        # ── Lynch LTGrowthMomentum: num_growth_ext × 5 ──
        r['CUSTOM_LYNCH_LT_GROWTH'] = str(num_gx * 5)

        # ── Lynch STGrowthMomentuem: 近4季 NI YoY > 0 的次數 × 5 ──
        # PHP: ProfitLoss_YoY_ForRating = 季度 NI YoY, 取近4季 count > 0
        st_count = 0
        if idx >= 3:
            for k in range(4):
                ci = idx - k
                pi = None  # 找去年同季 index
                for j in range(n):
                    if q_yr[j] == q_yr[ci] - 1 and q_qi[j] == q_qi[ci]:
                        pi = j
                        break
                if pi is not None and q_ni[ci] and q_ni[pi] and q_ni[pi] != 0:
                    yoy_val = (q_ni[ci] - q_ni[pi]) / abs(q_ni[pi]) * 100.0
                    if yoy_val > 0:
                        st_count += 1
        r['CUSTOM_LYNCH_ST_GROWTH'] = str(st_count * 5)

        # ── Lynch MarketProspect: 本季PE vs 去年同季PE → 0 ──
        # 需要日股價資料 (quarterly time-series 無日股價), 在 rating-signals 回 0
        r['CUSTOM_LYNCH_MKT_PROSPECT'] = '0'

        # ── Lynch EXDVDReturnAbility: 無除息資料 → 0 ──
        r['CUSTOM_LYNCH_EXDVD'] = '0'

        # ── Lynch Competitiveness: 無產業中位數 → 0 ──
        r['CUSTOM_LYNCH_COMPETE'] = '0'


_CALCULATORS['rating_signals'] = _calc_rating_signals
# Public: Rating Signals (季度時序)
async def get_rating_signals(stock_code, metrics, currency, period_type, period_count):
    """取得評分信號數據 (季度時序)"""
    result = await _execute_report(stock_code, metrics, currency, period_type, period_count, 'rating_signals')
    # ── Lynch MarketProspect: 需要日股價 → post-process ──
    if 'lynch_market_prospect' not in metrics:
        return result
    # 取日股價 + 用已有季度 EPS_NORM 算 PE
    try:
        now = datetime.now()
        start_d = now.replace(year=now.year - (pc // 4 + 2)).strftime('%m/%d/%Y')
        end_d = now.strftime('%m/%d/%Y')
        pricing_raw = await _client.request('get_pricing_info_time_series', {
            'identifiers': [sc],
            'properties': {
                'startDate': start_d, 'endDate': end_d,
                'currencyId': c, 'frequency': 'Daily',
                'currencyConversionModeId': 'HISTORICAL',
            },
        })
    except Exception:
        return result  # 取不到日股價就保持 0

    if not pricing_raw:
        return result

    # 取季度 EPS_NORM (result 裡不含 raw S&P 值, 需要重新 fetch)
    rows = result.get('data', [])
    try:
        eps_raw = await _fetch_chunked(sc, {'IQ_EPS_NORM', _JOIN_KEY}, c, f'IQ_CQ-{pc}')
    except Exception:
        return result
    if not eps_raw:
        return result

    # 建季度 EPS_NORM 列表 + TTM
    q_norm: List[tuple] = []
    for r in eps_raw:
        pd_str = r.get(_JOIN_KEY, '')
        dt = _parse_date(pd_str)
        if dt.year <= 1:
            continue
        qi = (dt.month - 1) // 3 + 1
        v = _to_f(r.get('IQ_EPS_NORM'))
        q_norm.append((dt.year, qi, v))
    q_norm.sort()
    # TTM: 每個位置取近4季加總
    ttm_list = []
    for i, (yr, qi, v) in enumerate(q_norm):
        if i >= 3:
            ttm = sum(x[2] for x in q_norm[i-3:i+1])
        else:
            ttm = v
        ttm_list.append((yr, qi, ttm))

    # 建日 PE map (key=YYYYMMDD, value=PE)
    p_rows = pricing_raw if isinstance(pricing_raw, list) else pricing_raw.get('data', [])
    daily_pe: Dict[str, float] = {}
    for pr in p_rows:
        ds = pr.get('date') or pr.get('pricingDate') or pr.get('asOfDate')
        dt = _parse_date(ds)
        if dt.year <= 1:
            continue
        close = _to_f(pr.get('IQ_CLOSEPRICE_ADJ') or pr.get('IQ_CLOSEPRICE'))
        if close <= 0:
            continue
        # carry-forward 最新的 EPS TTM
        eps_ttm = 0.0
        for fy, fq, ft in reversed(ttm_list):
            fdt = datetime(fy, fq * 3, 28)
            if fdt <= dt:
                eps_ttm = ft
                break
        if abs(eps_ttm) >= 1e-6:
            daily_pe[dt.strftime('%Y%m%d')] = close / eps_ttm

    # PHP 每季截止日: Q1<=0401, Q2<=0516, Q3<=0815, Q4<=1115
    _Q_CUTOFF = {1: '0401', 2: '0516', 3: '0815', 4: '1115'}

    # 按季取樣: 每季取 <= cutoff 的最新一天 PE + 記錄取樣日期
    quarterly_sampled: Dict[tuple, tuple] = {}  # (year,qi) → (date_str, pe_value)
    for dk in sorted(daily_pe.keys()):
        yr_s, mm_s = dk[:4], dk[4:6]
        try:
            yr_i = int(yr_s)
            mm_i = int(mm_s)
        except ValueError:
            continue
        qi = (mm_i - 1) // 3 + 1
        cutoff = f'{yr_s}{_Q_CUTOFF[qi]}'
        if dk <= cutoff and daily_pe[dk]:
            quarterly_sampled[(yr_i, qi)] = (dk, daily_pe[dk])

    # 寫回 result rows — PHP 邏輯:
    # 用取樣日期 -1 year，找去年同一天的 PE (±3天容許)
    # 找不到去年資料 → 10; curr >= prev → 10; curr < prev → 0

    for row in rows:
        cy = row.get('calendar_year', '')
        cq = row.get('calendar_quarter', '')
        try:
            yr = int(str(cy).strip())
            qi = int(str(cq).replace('Q', '').strip())
        except (ValueError, TypeError):
            continue
        sampled = quarterly_sampled.get((yr, qi))
        if not sampled:
            row['lynch_market_prospect'] = '10'  # 無取樣 → 10
            continue
        curr_date, curr_pe = sampled
        # 找去年同一天
        try:
            curr_dt = datetime.strptime(curr_date, '%Y%m%d')
            last_year_dt = curr_dt.replace(year=curr_dt.year - 1)
        except ValueError:
            # leap year edge case
            last_year_dt = curr_dt.replace(year=curr_dt.year - 1, day=28)
        # 嘗試找去年同日 ±3天 (PHP: exact → -1 → -2)
        prev_pe = None
        for offset in [0, -1, -2, -3, 1, 2, 3]:
            check_dt = last_year_dt + timedelta(days=offset)
            check_key = check_dt.strftime('%Y%m%d')
            if check_key in daily_pe:
                prev_pe = daily_pe[check_key]
                break
        if prev_pe is None:
            row['lynch_market_prospect'] = '10'  # 去年無資料 → 10
        elif curr_pe >= prev_pe:
            row['lynch_market_prospect'] = '10'
        else:
            row['lynch_market_prospect'] = '0'

    return result
# ═══════════════════════════════════════════════════════════════════════════════
# Public: 指標排名 / N季N年新高低 / 成長信號 (scalar)
# ═══════════════════════════════════════════════════════════════════════════════
async def get_indicator_signals(stock_code: str, metrics: List[str],
                                currency: str) -> Dict[str, Any]:
    """指標信號 — 15 個 scalar 指標，回傳單筆 row"""

    start_time = time.perf_counter()
    _validate_currency(currency)

    cfg = REPORT_REGISTRY['indicator_signals']
    requested = list(dict.fromkeys(metrics))
    invalid = set(requested) - cfg.allowed
    if invalid:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f'Invalid metrics: {invalid}')

    # 並行取 CQ-40 + CY-15 (+ 日股價若需零成長買賣點或PEG)
    needs_pricing = {'zero_growth_buy_point', 'zero_growth_sell_point', 'peg_5y_cagr'} & set(requested)
    sp_needed = cfg.deps | {_JOIN_KEY, 'IQ_CY', 'IQ_CQ', 'IQ_CAL_Y', 'IQ_CAL_Q'}
    fq_t = _fetch_chunked(stock_code, sp_needed, currency, 'IQ_CQ-40')
    fy_t = _fetch_chunked(stock_code, sp_needed, currency, 'IQ_CY-15')
    tasks = [fq_t, fy_t]
    if needs_pricing:
        now = datetime.now()
        start_d = now.replace(year=now.year - 3).strftime('%m/%d/%Y')
        end_d = now.strftime('%m/%d/%Y')
        pricing_t = _client.request('get_pricing_info_time_series', {
            'identifiers': [stock_code],
            'properties': {
                'startDate': start_d, 'endDate': end_d,
                'currencyId': currency, 'frequency': 'Daily',
                'currencyConversionModeId': 'HISTORICAL',
            },
        })
        tasks.append(pricing_t)
    results = await asyncio.gather(*tasks, return_exceptions=True)

    fq_data = results[0] if isinstance(results[0], list) else []
    fy_data = results[1] if isinstance(results[1], list) else []
    pricing_raw = results[2] if len(results) > 2 and not isinstance(results[2], BaseException) else []
    if not fq_data and not fy_data:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail='No data found')
    fq_data.sort(key=lambda x: _parse_date(x.get(_JOIN_KEY, '')))
    fy_data.sort(key=lambda x: _parse_date(x.get(_JOIN_KEY, '')))

    def _yr_sig(r):
        v = r.get('IQ_CAL_Y') or r.get('IQ_CY')
        try: return int(str(v).replace('Q', '').strip()) if v else None
        except Exception: return None

    def _qr_sig(r):
        v = r.get('IQ_CAL_Q') or r.get('IQ_CQ')
        try: return int(str(v).replace('Q', '').strip()) if v else None
        except Exception: return None

    # 建基礎數據
    yearly_fcf: Dict[int, float] = {}
    yearly_rev: Dict[int, float] = {}
    yearly_pat: Dict[int, float] = {}
    yearly_div: Dict[int, float] = {}   # 年度現金股利 (IQ_DIV_SHARE)
    for r in fy_data:
        yr = _yr_sig(r)
        if yr is None: continue
        yearly_fcf[yr] = _to_f(r.get('IQ_CASH_OPER')) + _to_f(r.get('IQ_CASH_INVEST'))
        yearly_rev[yr] = _to_f(r.get('IQ_TOTAL_REV'))
        yearly_pat[yr] = _to_f(r.get('IQ_NI_COMPANY')) if r.get('IQ_NI_COMPANY') is not None else _to_f(r.get('IQ_NI_AVAIL_INCL'))
        div_v = _to_f(r.get('IQ_DIV_SHARE'))
        if div_v > 0:
            yearly_div.setdefault(yr, 0.0)
            yearly_div[yr] += div_v

    # 零成長買賣點：解析日股價 → 年度最低 / 年度最高
    yearly_low: Dict[int, float] = {}    # {year: yearly_min_of_DailyLow}
    yearly_high: Dict[int, float] = {}   # {year: yearly_max_of_DailyHigh}
    if needs_pricing:
        price_rows = []
        if isinstance(pricing_raw, list):
            price_rows = pricing_raw
        elif isinstance(pricing_raw, dict) and 'data' in pricing_raw:
            price_rows = pricing_raw['data']
        for pr in price_rows:
            ds = pr.get('date') or pr.get('pricingDate') or pr.get('asOfDate')
            dt = _parse_date(ds)
            if dt.year == 1:
                continue
            yr = dt.year
            low_v = _to_f(pr.get('IQ_LOWPRICE'))
            high_v = _to_f(pr.get('IQ_HIGHPRICE'))
            if low_v > 0:
                yearly_low[yr] = min(yearly_low.get(yr, float('inf')), low_v)
            if high_v > 0:
                yearly_high[yr] = max(yearly_high.get(yr, 0.0), high_v)

    quarterly_pat: List[tuple] = []
    quarterly_norm_eps: List[tuple] = []   # for EPS_Trailing4Q
    monthly_rev: List[tuple] = []
    for r in fq_data:
        yr, qi = _yr_sig(r), _qr_sig(r)
        if yr is None or qi is None: continue
        ni = _to_f(r.get('IQ_NI_COMPANY')) if r.get('IQ_NI_COMPANY') is not None else _to_f(r.get('IQ_NI_AVAIL_INCL'))
        quarterly_pat.append((yr, qi, ni))
        quarterly_norm_eps.append((yr, qi, _to_f(r.get('IQ_EPS_NORM'))))
        rev = _to_f(r.get('IQ_TOTAL_REV'))
        m_rev = rev / 3.0 if rev else 0.0
        for mo in range(3):
            monthly_rev.append((yr, (qi - 1) * 3 + mo + 1, m_rev))

    # ProfitLoss YoY
    yearly_pat_yoy: Dict[int, float] = {}
    for yr in sorted(yearly_pat.keys()):
        prev = yearly_pat.get(yr - 1)
        # PHP cal_YoY: 兩值都 > 0 才計算
        curr_pat = yearly_pat.get(yr)
        if prev is not None and prev > 0 and curr_pat is not None and curr_pat > 0:
            yearly_pat_yoy[yr] = (curr_pat - prev) / prev * 100.0

    # N 期新高/新低共用函式
    def _count_consecutive(vals: List[tuple], is_high: bool) -> int:
        if not vals: return 0
        s = sorted(vals, key=lambda x: (x[0], x[1]) if len(x) == 3 else (x[0],), reverse=True)
        latest = s[0][-1]
        count = 1
        for i in range(1, len(s)):
            cmp = s[i][-1]
            if (is_high and latest >= cmp) or (not is_high and latest <= cmp):
                count += 1
            else:
                break
        return count

    # 計算各指標
    SP_MAP = cfg.user_to_sp
    out: Dict[str, Any] = {'identifier': stock_code}
    for m in requested:
        sp = SP_MAP.get(m)
        if not sp: continue

        if m == 'fcf_positive_years_7y':
            yrs = sorted(yearly_fcf.keys(), reverse=True)[:7]
            out[m] = sum(1 for y in yrs if yearly_fcf[y] > 0)
        elif m == 'fcf_negative_years_7y':
            yrs = sorted(yearly_fcf.keys(), reverse=True)[:7]
            out[m] = sum(1 for y in yrs if yearly_fcf[y] < 0)
        elif m in ('profit_n_quarter_high', 'profit_n_quarter_low'):
            out[m] = _count_consecutive(quarterly_pat, 'high' in m)
        elif m in ('profit_n_year_high', 'profit_n_year_low'):
            year_tuples = [(yr, yearly_pat[yr]) for yr in sorted(yearly_pat.keys(), reverse=True)]
            out[m] = _count_consecutive(year_tuples, 'high' in m)
        elif m in ('revenue_n_month_high', 'revenue_n_month_low'):
            out[m] = _count_consecutive(monthly_rev, 'high' in m)
        elif m in ('revenue_n_year_high', 'revenue_n_year_low'):
            year_tuples = [(yr, yearly_rev[yr]) for yr in sorted(yearly_rev.keys(), reverse=True)]
            out[m] = _count_consecutive(year_tuples, 'high' in m)
        elif m == 'revenue_ranking_n_month':
            if monthly_rev:
                s = sorted(monthly_rev, key=lambda x: (x[0], x[1]), reverse=True)
                latest = s[0][2]
                vals = sorted([v for yr, _, v in monthly_rev if yr >= 2004 and v], reverse=True)
                try: out[m] = vals.index(latest) + 1 if latest and vals else 0
                except ValueError: out[m] = 0
            else:
                out[m] = 0
        elif m == 'record_high_monthly_rev':
            if monthly_rev:
                s = sorted(monthly_rev, key=lambda x: (x[0], x[1]), reverse=True)
                latest = s[0][2]
                mx = max(v for _, _, v in monthly_rev)
                out[m] = bool(latest and mx and latest >= mx)
            else:
                out[m] = False
        elif m == 'eps_trailing_4q':
            # PHP: EPS_Trailing4Q = sum(近4季 NormalizedBasicEPS)
            if len(quarterly_norm_eps) >= 4:
                out[m] = round(sum(v for _, _, v in quarterly_norm_eps[-4:]), 4)
            elif quarterly_norm_eps:
                out[m] = round(sum(v for _, _, v in quarterly_norm_eps), 4)
            else:
                out[m] = None
        elif m == 'peg_5y_cagr':
            # PHP: PEG = PE_Trailing4Q / Profit_CAGR_5Y
            import math as _math
            # 1. EPS_Trailing4Q (sum of latest 4Q normalized EPS)
            eps_t4q = round(sum(v for _, _, v in quarterly_norm_eps[-4:]), 4) if len(quarterly_norm_eps) >= 4 else None
            # 2. Profit_CAGR_5Y (NI CAGR)
            cagr_val = None
            if yearly_pat:
                sorted_yrs = sorted(yearly_pat.keys())
                latest_yr = sorted_yrs[-1]
                curr_ni = yearly_pat.get(latest_yr)
                prev_ni = yearly_pat.get(latest_yr - 5)
                if curr_ni and prev_ni and curr_ni > 0 and prev_ni > 0:
                    cagr_val = (_math.pow(curr_ni / prev_ni, 1.0 / 5.0) - 1.0) * 100.0
            # 3. Latest closing price
            latest_price = None
            if pricing_raw:
                p_rows = pricing_raw if isinstance(pricing_raw, list) else pricing_raw.get('data', [])
                if p_rows:
                    latest_pr = max(p_rows, key=lambda x: _parse_date(x.get('date') or x.get('pricingDate') or x.get('asOfDate') or ''))
                    latest_price = _to_f(latest_pr.get('IQ_CLOSEPRICE'))
            # PEG = (Price / EPS) / CAGR
            if eps_t4q and eps_t4q > 0 and cagr_val and cagr_val > 0 and latest_price and latest_price > 0:
                pe = latest_price / eps_t4q
                out[m] = round(pe / cagr_val, 4)
            else:
                out[m] = None
        elif m in ('zero_growth_buy_point', 'zero_growth_sell_point'):
            # PHP 公式: DPS(最新) / avg(近3年 yearly_min_low 或 yearly_max_high) × 100
            # 四捨五入到 0.5 倍 → clamp
            is_buy = (m == 'zero_growth_buy_point')
            price_yearly = yearly_low if is_buy else yearly_high
            # 最新股利 (取最近有值的年度)
            latest_div = 0.0
            if yearly_div:
                latest_yr = max(yearly_div.keys())
                latest_div = yearly_div[latest_yr]
            # 近 3 年平均 (買:年度最低, 賣:年度最高)
            if price_yearly and latest_div > 0:
                recent_years = sorted(price_yearly.keys(), reverse=True)[:3]
                avg_price = sum(price_yearly[y] for y in recent_years) / len(recent_years)
                if avg_price > 0:
                    raw_val = round(((latest_div / avg_price) * 100) / 0.5) * 0.5
                    if is_buy:
                        raw_val = max(4.0, min(15.0, raw_val))
                    else:
                        raw_val = max(1.0, min(7.0, raw_val))
                    out[m] = raw_val
                else:
                    out[m] = None
            else:
                out[m] = None

    return {
        'success': True,
        'message': 'indicator_signals retrieved',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': [out],
    }
