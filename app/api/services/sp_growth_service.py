from __future__ import annotations
from fastapi import HTTPException, status
from typing import List, Dict, Any
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
import time, asyncio, math

from app.api.services.sp_financials_service import (
    _to_f, _safe_div, _parse_date, _clean, _validate_currency,
    _execute_report, _CALCULATORS, _fetch_chunked, _fetch_pricing,
    _JOIN_KEY, _logger, _match_price, _client,
)
from app.api.services.sp_financials_config import (
    META_MAP, META_API_KEYS, PRICING_METRIC, REPORT_REGISTRY,
    ReportConfig,
)

# ── 成長分析 (CAGR / YoY / 均值 / TTM) ──
GROWTH_ANALYSIS_METRICS = (
    ('profit_cagr_5y',           'CUSTOM_PROFIT_CAGR_5Y',         False),
    ('op_income_yoy',            'CUSTOM_OP_INC_YOY_GA',          False),
    ('return_on_total_cap_yoy',  'CUSTOM_ROTC_YOY',               False),
    ('stock_capital_growth_yoy', 'CUSTOM_STOCK_CAP_GROWTH_YOY',   False),
    ('avg_roa_5y',               'CUSTOM_AVG_ROA_5Y',              False),
    ('avg_roe_5y',               'CUSTOM_AVG_ROE_5Y',              False),
    ('avg_op_profit_5y_q',       'CUSTOM_AVG_OP_PROFIT_5Y_Q',     False),
    ('roa_parent_ttm',           'CUSTOM_ROA_PARENT_TTM',          False),
    ('roe_parent_ttm',           'CUSTOM_ROE_PARENT_TTM',          False),
    ('op_ttm_growth',            'CUSTOM_OP_TTM_GROWTH',           False),
)
GROWTH_ANALYSIS_DEPS = frozenset({
    'IQ_TOTAL_REV', 'IQ_GP', 'IQ_OPER_INC', 'IQ_TOTAL_ASSETS',
    'IQ_TOTAL_EQUITY', 'IQ_NI_COMPANY', 'IQ_NI_AVAIL_INCL',
    'IQ_LT_DEBT', 'IQ_SR_BONDS_NOTES', 'IQ_SUB_BONDS_NOTES',
    'IQ_BASIC_EPS_EXCL', 'IQ_COMMON',
    'IQ_RETURN_EQUITY', 'IQ_RETURN_ASSETS',
})

# ── 歷年比較 (當年/Y1~Y4 月營收 + 季OP/PAT) ──
YEARLY_COMPARISON_METRICS = (
    ('this_year_rev_monthly',  'CUSTOM_THIS_YEAR_REV_MONTHLY',  False),
    ('this_year_op_quarterly', 'CUSTOM_THIS_YEAR_OP_QUARTERLY', False),
    ('this_year_pat_quarterly', 'CUSTOM_THIS_YEAR_PAT_QUARTERLY', False),
    ('y1_rev_monthly',         'CUSTOM_Y1_REV_MONTHLY',         False),
    ('y1_op_quarterly',        'CUSTOM_Y1_OP_QUARTERLY',        False),
    ('y1_pat_quarterly',       'CUSTOM_Y1_PAT_QUARTERLY',       False),
    ('y2_rev_monthly',         'CUSTOM_Y2_REV_MONTHLY',         False),
    ('y2_op_quarterly',        'CUSTOM_Y2_OP_QUARTERLY',        False),
    ('y2_pat_quarterly',       'CUSTOM_Y2_PAT_QUARTERLY',       False),
    ('y3_rev_monthly',         'CUSTOM_Y3_REV_MONTHLY',         False),
    ('y3_op_quarterly',        'CUSTOM_Y3_OP_QUARTERLY',        False),
    ('y3_pat_quarterly',       'CUSTOM_Y3_PAT_QUARTERLY',       False),
    ('y4_rev_monthly',         'CUSTOM_Y4_REV_MONTHLY',         False),
    ('y4_op_quarterly',        'CUSTOM_Y4_OP_QUARTERLY',        False),
    ('y4_pat_quarterly',       'CUSTOM_Y4_PAT_QUARTERLY',       False),
    ('avg_rev_5y_monthly',     'CUSTOM_AVG_REV_5Y_MONTHLY',     False),
    ('avg_op_5y_quarterly',    'CUSTOM_AVG_OP_5Y_QUARTERLY',    False),
    ('avg_pat_5y_quarterly',   'CUSTOM_AVG_PAT_5Y_QUARTERLY',   False),
)
YEARLY_COMPARISON_DEPS = frozenset({
    'IQ_TOTAL_REV', 'IQ_OPER_INC', 'IQ_NI_COMPANY', 'IQ_NI_AVAIL_INCL',
})

# ── 股息分析 (PayoutRatio / CashDVDYield / 連續配息 / 基本面成長率) ──
DIVIDEND_ANALYSIS_METRICS = (
    ('total_cash_dividend',            'CUSTOM_TOTAL_CASH_DVD',             False),
    ('payout_ratio',                   'CUSTOM_PAYOUT_RATIO',               False),
    ('payout_ratio_avg_5y',            'CUSTOM_PAYOUT_RATIO_AVG_5Y',        False),
    ('cash_dvd_yield_yearly',          'CUSTOM_CASH_DVD_YIELD_YEARLY',      False),
    ('cash_dvd_yield_5y_avg',          'CUSTOM_CASH_DVD_YIELD_5Y_AVG',      False),
    ('cash_dividend_yoy',              'CUSTOM_CASH_DVD_YOY',               False),
    ('consecutive_dividend_growth',    'CUSTOM_CONSEC_DVD_GROWTH',          False),
    ('consecutive_dividend_decline',   'CUSTOM_CONSEC_DVD_DECLINE',         False),
    ('fundamental_growth_rate',        'CUSTOM_FGR',                        False),
    ('fundamental_growth_rate_optimism', 'CUSTOM_FGR_OPTIMISM',             False),
    ('fundamental_growth_rate_pessimism', 'CUSTOM_FGR_PESSIMISM',            False),
)
DIVIDEND_ANALYSIS_DEPS = frozenset({
    'IQ_DIV_SHARE', 'IQ_BASIC_EPS_EXCL',
    'IQ_NI_COMPANY', 'IQ_NI_AVAIL_INCL', 'IQ_TOTAL_EQUITY',
})

# ── 註冊到 REPORT_REGISTRY ──
REPORT_REGISTRY['growth_analysis'] = ReportConfig(GROWTH_ANALYSIS_METRICS, GROWTH_ANALYSIS_DEPS)
REPORT_REGISTRY['yearly_comparison'] = ReportConfig(YEARLY_COMPARISON_METRICS, YEARLY_COMPARISON_DEPS)
REPORT_REGISTRY['dividend_analysis'] = ReportConfig(DIVIDEND_ANALYSIS_METRICS, DIVIDEND_ANALYSIS_DEPS)


# ── 共用 helper：年度 / 淨利提取 ──

def _extract_year(row: Dict) -> int | None:
    """從 S&P row 提取年度值 (IQ_FY / IQ_CAL_Y → int)"""
    y_raw = row.get('IQ_FY') or row.get('IQ_CAL_Y')
    if y_raw is None:
        return None
    try:
        return int(str(y_raw).replace('Q', '').strip())
    except (ValueError, TypeError):
        return None


def _extract_quarter(row: Dict) -> int | None:
    """從 S&P row 提取季度值 (IQ_FQ / IQ_CAL_Q → int)"""
    q_raw = row.get('IQ_FQ') or row.get('IQ_CAL_Q')
    if q_raw is None:
        return None
    try:
        return int(str(q_raw).replace('Q', '').strip())
    except (ValueError, TypeError):
        return None


def _ni_comp(row: Dict) -> float:
    """取歸母淨利 (IQ_NI_COMPANY fallback IQ_NI_AVAIL_INCL)"""
    return _to_f(row.get('IQ_NI_COMPANY')) if row.get('IQ_NI_COMPANY') is not None else _to_f(row.get('IQ_NI_AVAIL_INCL'))

def _calc_growth_analysis(data: List[Dict],**_):
    """成長分析: CAGR / YoY / 均值 / TTM"""
    data.sort(key=lambda x: _parse_date(x.get(_JOIN_KEY,'')))

    # ── helper: 找去年同季 row ──
    def _find_prev_year_row(idx, rows):
        r = rows[idx]
        y_raw = r.get('IQ_FY') or r.get('IQ_CAL_Y')
        q_raw = r.get('IQ_FQ') or r.get('IQ_CAL_Q')
        if y_raw is None or q_raw is None:
            return None
        try:
            c_y = int(str(y_raw).replace('Q','').strip())
            c_q = str(q_raw).replace('Q','').strip()
        except Exception:
            return None
        for pr in rows[:idx]:
            py = pr.get('IQ_FY') or pr.get('IQ_CAL_Y')
            pq = pr.get('IQ_FQ') or pr.get('IQ_CAL_Q')
            if py and pq:
                try:
                    if int(str(py).replace('Q','').strip()) == c_y - 1 and str(pq).replace('Q','').strip() == c_q:
                        return pr
                except Exception:
                    pass
        return None

    # ── helper: 取年度 key ──
    def _year_key(r):
        y_raw = r.get('IQ_FY') or r.get('IQ_CAL_Y')
        if y_raw is None:
            return None
        try:
            return int(str(y_raw).replace('Q','').strip())
        except Exception:
            return None

    # ── helper: 取季度 key (str) ──
    def _quarter_key(r):
        q_raw = r.get('IQ_FQ') or r.get('IQ_CAL_Q')
        if q_raw is None:
            return None
        return str(q_raw).replace('Q','').strip()

    # ── 建立 ROE / ROA / ROTC 按期間索引 ──
    # 非台股: 直接用 S&P passthrough IQ_RETURN_EQUITY / IQ_RETURN_ASSETS
    # [TW_STOCK_FALLBACK] 台股接入時改用 _cal_xbrl_value 自算 (見下方保留邏輯)
    period_data: Dict[str, Dict] = {}   # key = 'YYYYQN' or 'YYYY', val = row
    for r in data:
        yr = _year_key(r)
        qs = _quarter_key(r)
        if yr is None:
            continue
        pk = f"{yr}Q{qs}" if qs else str(yr)
        period_data[pk] = r

    def _get_prev_period_key(pk):
        """PHP late_time: 取前一期 key"""
        if 'Q' in pk:
            yr = int(pk[:4])
            q = int(pk[-1])
            if q == 1:
                return f"{yr-1}Q4"
            return f"{yr}Q{q-1}"
        else:
            return str(int(pk) - 1)

    # ── 用 S&P passthrough 值建立 roe/roa/rotc 索引 ──
    # 優先用 IQ_RETURN_EQUITY/ASSETS (S&P 預算值)
    # 若 S&P 不提供 (get_financials_historical 可能不回傳 ratio mnemonics)
    # → fallback 自算: NI / avg(Equity/Assets) × 100
    # [TW_STOCK_FALLBACK] 台股: 永遠走自算路徑
    roe_by_period: Dict[str, float] = {}
    roa_by_period: Dict[str, float] = {}
    rotc_by_period: Dict[str, float] = {}
    sorted_pks = sorted(period_data.keys())
    for pk in sorted_pks:
        r = period_data[pk]
        prev_pk = _get_prev_period_key(pk)
        prev_r = period_data.get(prev_pk)
        ni_comp = _to_f(r.get('IQ_NI_COMPANY')) if r.get('IQ_NI_COMPANY') is not None else _to_f(r.get('IQ_NI_AVAIL_INCL'))

        # ROE: 優先 S&P passthrough, fallback 自算
        roe_v = _to_f(r.get('IQ_RETURN_EQUITY'))
        if roe_v != 0.0:
            roe_by_period[pk] = roe_v
        elif ni_comp and prev_r:
            eq_c = _to_f(r.get('IQ_TOTAL_EQUITY'))
            eq_p = _to_f(prev_r.get('IQ_TOTAL_EQUITY'))
            if eq_c and eq_p:
                avg_eq = (eq_c + eq_p) * 0.5
                if abs(avg_eq) > 1e-9:
                    roe_by_period[pk] = round(ni_comp / avg_eq * 100, 4)

        # ROA: 優先 S&P passthrough, fallback 自算
        roa_v = _to_f(r.get('IQ_RETURN_ASSETS'))
        if roa_v != 0.0:
            roa_by_period[pk] = roa_v
        elif ni_comp and prev_r:
            ta_c = _to_f(r.get('IQ_TOTAL_ASSETS'))
            ta_p = _to_f(prev_r.get('IQ_TOTAL_ASSETS'))
            if ta_c and ta_p:
                avg_ta = (ta_c + ta_p) * 0.5
                if abs(avg_ta) > 1e-9:
                    roa_by_period[pk] = round(ni_comp / avg_ta * 100, 4)

        # ROTC: 自算 (S&P 無 Greenblatt 版本)
        eq_curr = _to_f(r.get('IQ_TOTAL_EQUITY'))
        lt_d = _to_f(r.get('IQ_LT_DEBT'))
        sr = _to_f(r.get('IQ_SR_BONDS_NOTES'))
        sub = _to_f(r.get('IQ_SUB_BONDS_NOTES'))
        tc_curr = lt_d + sr + sub + eq_curr
        if prev_r:
            p_ltd = _to_f(prev_r.get('IQ_LT_DEBT'))
            p_sr = _to_f(prev_r.get('IQ_SR_BONDS_NOTES'))
            p_sub = _to_f(prev_r.get('IQ_SUB_BONDS_NOTES'))
            p_eq = _to_f(prev_r.get('IQ_TOTAL_EQUITY'))
            tc_prev = p_ltd + p_sr + p_sub + p_eq
        else:
            tc_prev = None
        if ni_comp and tc_curr and tc_prev:
            avg_tc = (tc_curr + tc_prev) * 0.5
            if abs(avg_tc) > 1e-9:
                rotc_by_period[pk] = round(ni_comp / avg_tc * 100, 4)

    # ── AverageROE_5Y / AverageROA_5Y: 取年度值，近5年平均 ──
    def _extract_yearly_or_synthesize(period_dict, denominator_key):
        """優先取年度值，無則從季度合成"""
        year_vals: Dict[int, float] = {}
        # 1) 直取年度值
        for pk, v in period_dict.items():
            if 'Q' not in pk:
                try:
                    year_vals[int(pk)] = v
                except Exception:
                    pass
        if year_vals:
            return year_vals
        # 2) 從季度合成年度: sum(Q1..Q4 NI) / avg(Q4, prev_Q4) × 100
        yearly_q: Dict[int, Dict[int, Dict]] = {}
        for pk, row in period_data.items():
            if 'Q' not in pk:
                continue
            try:
                y, q = int(pk[:4]), int(pk[-1])
                yearly_q.setdefault(y, {})[q] = row
            except Exception:
                pass
        for y in sorted(yearly_q.keys()):
            qs = yearly_q[y]
            if len(qs) < 4:
                continue
            annual_ni = 0.0
            for qn in range(1, 5):
                qr = qs.get(qn)
                if qr is None:
                    annual_ni = None; break
                ni = _to_f(qr.get('IQ_NI_COMPANY')) if qr.get('IQ_NI_COMPANY') is not None else _to_f(qr.get('IQ_NI_AVAIL_INCL'))
                annual_ni += ni
            if not annual_ni:
                continue
            d_c = _to_f(qs[4].get(denominator_key))
            prev_q4 = yearly_q.get(y - 1, {}).get(4)
            d_p = _to_f(prev_q4.get(denominator_key)) if prev_q4 else 0.0
            if d_c and d_p:
                avg_d = (d_c + d_p) * 0.5
                if abs(avg_d) > 1e-9:
                    year_vals[y] = round(annual_ni / avg_d * 100, 4)
        return year_vals

    yearly_roe_annual = _extract_yearly_or_synthesize(roe_by_period, 'IQ_TOTAL_EQUITY')
    yearly_roa_annual = _extract_yearly_or_synthesize(roa_by_period, 'IQ_TOTAL_ASSETS')

    # ── 建立年度指標 dict (用於 CAGR) ──
    yearly_ni: Dict[int,float] = {}
    for r in data:
        yr = _year_key(r)
        if yr is None:
            continue
        ni_v = _to_f(r.get('IQ_NI_COMPANY')) if r.get('IQ_NI_COMPANY') is not None else _to_f(r.get('IQ_NI_AVAIL_INCL'))
        if ni_v != 0.0:
            yearly_ni[yr] = ni_v

    for i, r in enumerate(data):
        yr = _year_key(r)
        prev_row = _find_prev_year_row(i, data)
        qs = _quarter_key(r)
        pk = f"{yr}Q{qs}" if yr is not None and qs else (str(yr) if yr is not None else None)

        # ── CAGR 5Y: Profit (NI) ──
        def _cagr(yearly_dict, yr_val):
            if yr_val is None:
                return '0.0'
            curr = yearly_dict.get(yr_val)
            prev5 = yearly_dict.get(yr_val - 5)
            if curr and prev5 and curr > 0 and prev5 > 0:
                return str((math.pow(curr / prev5, 1.0 / 5.0) - 1.0) * 100.0)
            return '0.0'

        r['CUSTOM_PROFIT_CAGR_5Y'] = _cagr(yearly_ni, yr)

        # ── YoY: OperatingIncome ──
        c_oi = _to_f(r.get('IQ_OPER_INC'))
        p_oi = _to_f(prev_row.get('IQ_OPER_INC')) if prev_row else 0.0
        # PHP cal_YoY: 兩值都 > 0 才計算
        r['CUSTOM_OP_INC_YOY_GA'] = str(_safe_div((c_oi - p_oi) * 100, p_oi)) if prev_row and c_oi > 0 and p_oi > 0 else None

        # ── YoY: ReturnOnTotalCapital ──
        # PHP filter 邏輯: ReturnOnTotalCapital 有 2 個 source_accounts
        # (ProfitLoss...Parent, TotalCapital)，且不含 Margin/EPS/Revenue
        # → filter YoY 對 source_accounts[0] (NI_parent) 做 cal_YoY
        # → 實際公式: (NI_parent_curr / NI_parent_prev_year - 1) × 100
        c_ni = _to_f(r.get('IQ_NI_COMPANY')) if r.get('IQ_NI_COMPANY') is not None else _to_f(r.get('IQ_NI_AVAIL_INCL'))
        p_ni = 0.0
        if prev_row:
            p_ni = _to_f(prev_row.get('IQ_NI_COMPANY')) if prev_row.get('IQ_NI_COMPANY') is not None else _to_f(prev_row.get('IQ_NI_AVAIL_INCL'))
        # PHP cal_YoY: curr > 0 AND prev > 0
        r['CUSTOM_ROTC_YOY'] = str((c_ni / p_ni - 1) * 100) if prev_row and c_ni > 0 and p_ni > 0 else None

        # ── YoY: StockCapitalGrowth ──
        # PHP: source = IssuedCapital → (curr / prev - 1) * 100
        # PHP IssuedCapital = 股本 → S&P IQ_COMMON (Common Stock / Ordinary Share Capital)
        c_cap = _to_f(r.get('IQ_COMMON'))
        p_cap = _to_f(prev_row.get('IQ_COMMON')) if prev_row else 0.0
        # PHP: 兩值都 > 0 才計算
        r['CUSTOM_STOCK_CAP_GROWTH_YOY'] = str(_safe_div((c_cap - p_cap) * 100, p_cap)) if prev_row and c_cap > 0 and p_cap > 0 else None

        # ── 5Y 均值: ROA / ROE ──
        # PHP: AverageROE_5Y = cal_avg(ROE_Parent annual values, 5, 'year')
        # cal_avg: krsort → 移除當前年(若null) → 取前5筆 → sum/count
        def _avg_5y(yearly_dict, yr_val):
            if yr_val is None:
                return '0.0'
            # 降序排序，取前5年（含當年）有值的
            sorted_yrs = sorted([y for y in yearly_dict.keys() if y <= yr_val], reverse=True)
            # PHP cal_avg: 如果當前年值是 null 則移除，然後取前 range(5) 筆
            vals = [yearly_dict[y] for y in sorted_yrs[:5]]
            if not vals:
                return '0.0'
            return str(sum(vals) / len(vals))

        r['CUSTOM_AVG_ROA_5Y'] = _avg_5y(yearly_roa_annual, yr)
        r['CUSTOM_AVG_ROE_5Y'] = _avg_5y(yearly_roe_annual, yr)

        # ── AverageOperatingProfit_5Y_EveryQuarter ──
        # PHP: source = ProfitLossFromOperatingActivities_Alternative
        # PHP 邏輯: 以 $now_year = last_quarter 的年份為基準
        #   遍歷所有季度資料 (krsort)，只取 use_year < now_year 的資料
        #   按季度分組，每組最多取 5 筆，算平均
        # ua-gidp: 對每一筆 row，取同季前 5 年 (排除當前年) 的 OI 平均
        if yr is not None and qs is not None:
            q_vals = []
            for pr in data[:i]:
                p_yr = _year_key(pr)
                p_q = _quarter_key(pr)
                if p_yr is not None and p_q is not None:
                    if p_q == qs and p_yr < yr and yr - p_yr <= 5:
                        oi_val = _to_f(pr.get('IQ_OPER_INC'))
                        if oi_val:  # PHP: $period_value && ...
                            q_vals.append(oi_val)
            r['CUSTOM_AVG_OP_PROFIT_5Y_Q'] = str(sum(q_vals) / len(q_vals)) if q_vals else '0.0'
        else:
            r['CUSTOM_AVG_OP_PROFIT_5Y_Q'] = '0.0'

        # ── TTM: ROA / ROE ──
        # 標準公式: sum(近4季 NI) / avg(4季前 TA or TE, 當季 TA or TE) × 100
        # 注: S&P CQ IQ_RETURN_ASSETS/EQUITY 不是單季 ROA/ROE，不可直接加總
        if pk and 'Q' in pk:
            try:
                yr_i = int(pk[:4])
                q_i = int(pk[-1])
                # 收集近4季的 NI 和當季的 TA/TE
                ttm_ni_vals = []
                oldest_pk = None
                for off in range(4):
                    tq = q_i - off
                    ty = yr_i
                    while tq <= 0:
                        tq += 4
                        ty -= 1
                    tpk = f"{ty}Q{tq}"
                    tr = period_data.get(tpk)
                    if tr:
                        ni_v = _to_f(tr.get('IQ_NI_COMPANY')) if tr.get('IQ_NI_COMPANY') is not None else _to_f(tr.get('IQ_NI_AVAIL_INCL'))
                        ttm_ni_vals.append(ni_v)
                        if off == 3:
                            oldest_pk = tpk
                    else:
                        ttm_ni_vals.append(None)
                # 4季前一期 (TTM 分母起點)
                begin_pk = _get_prev_period_key(oldest_pk) if oldest_pk else None
                begin_r = period_data.get(begin_pk) if begin_pk else None

                if all(v is not None for v in ttm_ni_vals):
                    ttm_ni = sum(ttm_ni_vals)
                    # ROA TTM: sum(4Q NI) / avg(begin TA, current TA) × 100
                    ta_curr = _to_f(r.get('IQ_TOTAL_ASSETS'))
                    ta_begin = _to_f(begin_r.get('IQ_TOTAL_ASSETS')) if begin_r else 0.0
                    if ta_curr and ta_begin:
                        avg_ta = (ta_begin + ta_curr) * 0.5
                        r['CUSTOM_ROA_PARENT_TTM'] = str(round(ttm_ni / avg_ta * 100, 4)) if abs(avg_ta) > 1e-9 else '0.0'
                    else:
                        r['CUSTOM_ROA_PARENT_TTM'] = '0.0'
                    # ROE TTM: sum(4Q NI) / avg(begin TE, current TE) × 100
                    te_curr = _to_f(r.get('IQ_TOTAL_EQUITY'))
                    te_begin = _to_f(begin_r.get('IQ_TOTAL_EQUITY')) if begin_r else 0.0
                    if te_curr and te_begin:
                        avg_te = (te_begin + te_curr) * 0.5
                        r['CUSTOM_ROE_PARENT_TTM'] = str(round(ttm_ni / avg_te * 100, 4)) if abs(avg_te) > 1e-9 else '0.0'
                    else:
                        r['CUSTOM_ROE_PARENT_TTM'] = '0.0'
                else:
                    r['CUSTOM_ROA_PARENT_TTM'] = '0.0'
                    r['CUSTOM_ROE_PARENT_TTM'] = '0.0'
            except Exception:
                r['CUSTOM_ROA_PARENT_TTM'] = '0.0'
                r['CUSTOM_ROE_PARENT_TTM'] = '0.0'
        else:
            # 年度 row — 直接用 S&P passthrough 年度值
            r['CUSTOM_ROA_PARENT_TTM'] = str(roa_by_period.get(pk, 0.0)) if pk else '0.0'
            r['CUSTOM_ROE_PARENT_TTM'] = str(roe_by_period.get(pk, 0.0)) if pk else '0.0'

        # ── TTM Growth: OperatingIncome ──
        # (近4Q合計 - 去年近4Q合計) / abs(去年近4Q合計) × 100
        if i >= 7:
            ttm_oi_curr = sum(_to_f(data[i - j].get('IQ_OPER_INC')) for j in range(4))
            ttm_oi_prev = sum(_to_f(data[i - 4 - j].get('IQ_OPER_INC')) for j in range(4))
            # PHP cal_YoY: 兩值都 > 0 才計算
            r['CUSTOM_OP_TTM_GROWTH'] = str(_safe_div((ttm_oi_curr - ttm_oi_prev) * 100, ttm_oi_prev)) if ttm_oi_curr > 0 and ttm_oi_prev > 0 else None
        else:
            r['CUSTOM_OP_TTM_GROWTH'] = '0.0'

def _calc_monthly_revenue(data: List[Dict],**_):
    """月營收分析: 非台股用季度 Revenue / 3 模擬月營收，計算 YoY / MoM / 均值 / 累計 / YTD"""
    data.sort(key=lambda x: _parse_date(x.get(_JOIN_KEY,'')))

    # ── Step 1: 季度 Revenue → 月度展開 ──
    mm: Dict[str,float] = {}   # key='YYYYMM', value=monthly_rev
    Q_MONTHS = {'1':['01','02','03'],'2':['04','05','06'],'3':['07','08','09'],'4':['10','11','12']}
    for r in data:
        y_raw = r.get('IQ_FY') or r.get('IQ_CAL_Y')
        q_raw = r.get('IQ_FQ') or r.get('IQ_CAL_Q')
        if y_raw is None or q_raw is None:
            continue
        try:
            ys = str(int(str(y_raw).replace('Q','').strip()))
            qs = str(q_raw).replace('Q','').strip()
            v = _to_f(r.get('IQ_TOTAL_REV')) / 3.0
            for m in Q_MONTHS.get(qs,[]):
                mm[f'{ys}{m}'] = v
        except Exception:
            pass

    # 排序月份 key
    sorted_months = sorted(mm.keys())

    # ── Step 2: 滾動 N 月 加總 / 均值 ──
    def _rolling(end_key: str, n: int):
        """取 end_key 往前 n 個月的值列表"""
        try:
            edt = datetime.strptime(end_key, '%Y%m')
            vals = []
            for off in range(n):
                k = (edt - relativedelta(months=off)).strftime('%Y%m')
                if k in mm:
                    vals.append(mm[k])
            return vals
        except Exception:
            return []

    # ── Step 3: YTD 計算 ──
    ytd_map: Dict[str,float] = {}   # key='YYYYMM'
    for mk in sorted_months:
        yr = mk[:4]
        mo = int(mk[4:6])
        total = 0.0
        for m_i in range(1, mo + 1):
            k = f"{yr}{m_i:02d}"
            total += mm.get(k, 0.0)
        ytd_map[mk] = total

    # ── Step 4: 針對每筆季度 row 寫入 CUSTOM_ 欄位 ──

    for r in data:
        y_raw = r.get('IQ_FY') or r.get('IQ_CAL_Y')
        q_raw = r.get('IQ_FQ') or r.get('IQ_CAL_Q')
        if y_raw is None or q_raw is None:
            # 沒有時間資訊 → 全部填 0
            for sfx in ('CURRENT','YOY','MOM','3M_AVG','12M_AVG','3M_CUM','12M_CUM',
                        '12M_TOTAL_YOY','3M_CUM_YOY','12M_CUM_YOY','YTD','YTD_YOY'):
                r[f'CUSTOM_MONTHLY_REV_{sfx}'] = '0.0'
            continue

        try:
            yi = int(str(y_raw).replace('Q','').strip())
            qs = str(q_raw).replace('Q','').strip()
            # 該季最後一個月 key (下方 dict lookup 取代)
            q_end_month = {'1':'03','2':'06','3':'09','4':'12'}
            cm = f"{yi}{q_end_month[qs]}"
        except Exception:
            for sfx in ('CURRENT','YOY','MOM','3M_AVG','12M_AVG','3M_CUM','12M_CUM',
                        '12M_TOTAL_YOY','3M_CUM_YOY','12M_CUM_YOY','YTD','YTD_YOY'):
                r[f'CUSTOM_MONTHLY_REV_{sfx}'] = '0.0'
            continue

        cv = mm.get(cm, 0.0)

        # 基礎月營收
        r['CUSTOM_MONTHLY_REV_CURRENT'] = str(cv)

        # ── YoY ──
        prev_y_key = f"{yi-1}{cm[4:6]}"
        pv_y = mm.get(prev_y_key, 0.0)
        # PHP cal_YoY: 兩值都 > 0 才計算
        r['CUSTOM_MONTHLY_REV_YOY'] = str(_safe_div((cv - pv_y) * 100, pv_y)) if cv > 0 and pv_y > 0 else None

        # ── MoM (3 months back, 因非台股同季3月值相同) ──
        try:
            edt = datetime.strptime(cm, '%Y%m')
            prev_m_key = (edt - relativedelta(months=3)).strftime('%Y%m')
            pv_m = mm.get(prev_m_key, 0.0)
            # PHP cal_YoY: 兩值都 > 0 才計算
            r['CUSTOM_MONTHLY_REV_MOM'] = str(_safe_div((cv - pv_m) * 100, pv_m)) if cv > 0 and pv_m > 0 else None
        except Exception:
            r['CUSTOM_MONTHLY_REV_MOM'] = '0.0'

        # ── 3M / 12M Average ──
        vals_3 = _rolling(cm, 3)
        vals_12 = _rolling(cm, 12)
        r['CUSTOM_MONTHLY_REV_3M_AVG'] = str(sum(vals_3) / len(vals_3)) if vals_3 else '0.0'
        r['CUSTOM_MONTHLY_REV_12M_AVG'] = str(sum(vals_12) / len(vals_12)) if vals_12 else '0.0'

        # ── 3M / 12M Cumulative ──
        r['CUSTOM_MONTHLY_REV_3M_CUM'] = str(sum(vals_3)) if vals_3 else '0.0'
        r['CUSTOM_MONTHLY_REV_12M_CUM'] = str(sum(vals_12)) if vals_12 else '0.0'

        # ── 12M Total YoY ──
        sum_12 = sum(vals_12) if len(vals_12) == 12 else 0.0
        prev_12_key = (datetime.strptime(cm, '%Y%m') - relativedelta(years=1)).strftime('%Y%m')
        vals_12_prev = _rolling(prev_12_key, 12)
        sum_12_prev = sum(vals_12_prev) if len(vals_12_prev) == 12 else 0.0
        # PHP cal_YoY: 兩值都 > 0 才計算
        r['CUSTOM_MONTHLY_REV_12M_TOTAL_YOY'] = str(_safe_div((sum_12 - sum_12_prev) * 100, sum_12_prev)) if sum_12 > 0 and sum_12_prev > 0 else None

        # ── 3M Cumulative YoY ──
        sum_3 = sum(vals_3) if len(vals_3) == 3 else 0.0
        prev_3_key = (datetime.strptime(cm, '%Y%m') - relativedelta(years=1)).strftime('%Y%m')
        vals_3_prev = _rolling(prev_3_key, 3)
        sum_3_prev = sum(vals_3_prev) if len(vals_3_prev) == 3 else 0.0
        # PHP cal_YoY: 兩值都 > 0 才計算
        r['CUSTOM_MONTHLY_REV_3M_CUM_YOY'] = str(_safe_div((sum_3 - sum_3_prev) * 100, sum_3_prev)) if sum_3 > 0 and sum_3_prev > 0 else None

        # ── 12M Cumulative YoY (same as Total YoY) ──
        r['CUSTOM_MONTHLY_REV_12M_CUM_YOY'] = r['CUSTOM_MONTHLY_REV_12M_TOTAL_YOY']

        # ── YTD ──
        r['CUSTOM_MONTHLY_REV_YTD'] = str(ytd_map.get(cm, 0.0))

        # ── YTD YoY ──
        c_ytd = ytd_map.get(cm, 0.0)
        prev_ytd_key = f"{yi-1}{cm[4:6]}"
        p_ytd = ytd_map.get(prev_ytd_key, 0.0)
        # PHP cal_YoY: 兩值都 > 0 才計算
        r['CUSTOM_MONTHLY_REV_YTD_YOY'] = str(_safe_div((c_ytd - p_ytd) * 100, p_ytd)) if c_ytd > 0 and p_ytd > 0 else None



# Calculator 註冊
_CALCULATORS['growth_analysis'] = _calc_growth_analysis

# Public API
async def get_growth_analysis(stock_code, metrics, currency, period_type, period_count):
    """取得成長分析指標 — 自動加大取得期數以支援 5Y CAGR/均值計算"""
    _MIN_FETCH_YEARS = 7  # 5Y 歷史 + 當年 + 1Y buffer
    min_fetch = _MIN_FETCH_YEARS * 4 if period_type in ('CQ', 'FQ') else _MIN_FETCH_YEARS
    fetch_count = max(period_count, min_fetch)
    result = await _execute_report(stock_code, metrics, currency, period_type, fetch_count, 'growth_analysis')
    # 裁切回使用者要求的期數（取最新 N 筆）
    if len(result.get('data', [])) > period_count:
        result['data'] = result['data'][-period_count:]
        result['message'] = f'growth_analysis retrieved ({period_type}-{period_count})'
    return result

# ═══════════════════════════════════════════════════════════════════════════════
# Public: 歷年比較 (ThisYear / Y1~Y4 月營收 + 季OP/PAT + 5年平均)
# ═══════════════════════════════════════════════════════════════════════════════
async def get_yearly_comparison(stock_code: str, metrics: List[str], currency: str,
                                period_type: str, period_count: int) -> Dict[str, Any]:
    """歷年比較 — 取 FQ 季度資料並按年歸組，回傳各年度月營收 / 季OP / 季PAT dict"""

    start_time = time.perf_counter()
    _validate_currency(currency)

    cfg = REPORT_REGISTRY['yearly_comparison']
    requested = list(dict.fromkeys(metrics))
    invalid = set(requested) - cfg.allowed
    if invalid:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f'Invalid metrics: {invalid}')

    # 取季度資料 (至少 FQ-24 = 6 年)
    sp_needed = cfg.deps | {_JOIN_KEY, 'IQ_FY', 'IQ_FQ', 'IQ_CAL_Y', 'IQ_CAL_Q'}
    fq_count = max(period_count, 24)
    fq_data = await _fetch_chunked(stock_code, sp_needed, currency, f'IQ_FQ-{fq_count}')

    if not fq_data:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail='No data found')

    fq_data.sort(key=lambda x: _parse_date(x.get(_JOIN_KEY, '')))

    # ── 解析每筆季度 → {year: {quarter: {rev, op, pat}}} ──
    yearly_q: Dict[int, Dict[int, Dict[str, float]]] = {}
    for r in fq_data:
        y_raw = r.get('IQ_CAL_Y') or r.get('IQ_FY')
        q_raw = r.get('IQ_CAL_Q') or r.get('IQ_FQ')
        if y_raw is None or q_raw is None:
            continue
        try:
            yr = int(str(y_raw).replace('Q', '').strip())
            qi = int(str(q_raw).replace('Q', '').strip())
        except Exception:
            continue
        rev = _to_f(r.get('IQ_TOTAL_REV'))
        op = _to_f(r.get('IQ_OPER_INC'))
        ni = _to_f(r.get('IQ_NI_COMPANY')) if r.get('IQ_NI_COMPANY') is not None else _to_f(r.get('IQ_NI_AVAIL_INCL'))
        yearly_q.setdefault(yr, {})[qi] = {'rev': rev, 'op': op, 'pat': ni}

    if not yearly_q:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail='No quarterly data found')

    # 決定 "ThisYear" 基準年 (最新有資料的年度)
    sorted_years = sorted(yearly_q.keys(), reverse=True)
    base_year = sorted_years[0]

    # 建立各年 dict: 月營收(01~12) / 季OP(Q1~Q4) / 季PAT(Q1~Q4)
    def _build_year_data(yr: int) -> Dict[str, Any]:
        qd = yearly_q.get(yr, {})
        rev_monthly: Dict[str, Any] = {}
        for qi in range(1, 5):
            if qi in qd:
                m_rev = qd[qi]['rev'] / 3.0 if qd[qi]['rev'] else 0.0
                for m_offset in range(3):
                    month_num = (qi - 1) * 3 + m_offset + 1
                    rev_monthly[f'{month_num:02d}'] = round(m_rev, 4) if m_rev else None
        op_quarterly: Dict[str, Any] = {}
        for qi in range(1, 5):
            if qi in qd:
                op_quarterly[f'Q{qi}'] = round(qd[qi]['op'], 4) if qd[qi]['op'] else None
        pat_quarterly: Dict[str, Any] = {}
        for qi in range(1, 5):
            if qi in qd:
                pat_quarterly[f'Q{qi}'] = round(qd[qi]['pat'], 4) if qd[qi]['pat'] else None
        return {'rev_monthly': rev_monthly, 'op_quarterly': op_quarterly, 'pat_quarterly': pat_quarterly}

    year_data: Dict[int, Dict] = {}
    for offset in range(5):
        year_data[offset] = _build_year_data(base_year - offset)

    # 5年平均: 取 Y1~Y5 (排除 ThisYear 可能不完整)
    avg_rev_monthly: Dict[str, Any] = {}
    avg_op_quarterly: Dict[str, Any] = {}
    avg_pat_quarterly: Dict[str, Any] = {}
    for m in range(1, 13):
        mk = f'{m:02d}'
        vals = []
        for off in range(1, 6):
            qd = yearly_q.get(base_year - off, {})
            qi = (m - 1) // 3 + 1
            if qi in qd and qd[qi]['rev']:
                vals.append(qd[qi]['rev'] / 3.0)
        avg_rev_monthly[mk] = round(sum(vals) / len(vals), 4) if vals else None
    for qi in range(1, 5):
        qk = f'Q{qi}'
        op_v, pat_v = [], []
        for off in range(1, 6):
            qd = yearly_q.get(base_year - off, {})
            if qi in qd:
                if qd[qi]['op']:
                    op_v.append(qd[qi]['op'])
                if qd[qi]['pat']:
                    pat_v.append(qd[qi]['pat'])
        avg_op_quarterly[qk] = round(sum(op_v) / len(op_v), 4) if op_v else None
        avg_pat_quarterly[qk] = round(sum(pat_v) / len(pat_v), 4) if pat_v else None

    # 組裝輸出
    OFFSET_PREFIX = {0: 'this_year', 1: 'y1', 2: 'y2', 3: 'y3', 4: 'y4'}
    SP_MAP = cfg.user_to_sp
    out: Dict[str, Any] = {'identifier': stock_code, 'base_year': base_year}
    for m in requested:
        sp = SP_MAP.get(m)
        if not sp:
            continue
        if m == 'avg_rev_5y_monthly':
            out[m] = avg_rev_monthly
        elif m == 'avg_op_5y_quarterly':
            out[m] = avg_op_quarterly
        elif m == 'avg_pat_5y_quarterly':
            out[m] = avg_pat_quarterly
        else:
            for offset, prefix in OFFSET_PREFIX.items():
                if m.startswith(prefix):
                    suffix = m[len(prefix) + 1:]
                    yd = year_data.get(offset, {})
                    if 'rev_monthly' in suffix:
                        out[m] = yd.get('rev_monthly', {})
                    elif 'op_quarterly' in suffix:
                        out[m] = yd.get('op_quarterly', {})
                    elif 'pat_quarterly' in suffix:
                        out[m] = yd.get('pat_quarterly', {})
                    break

    return {
        'success': True,
        'message': f'yearly_comparison retrieved (base_year={base_year})',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': [out],
    }

# ═══════════════════════════════════════════════════════════════════════════════
# Public: 月營收分析 (回傳月度 row，period key = YYYYMM)
# ═══════════════════════════════════════════════════════════════════════════════

# 月營收所有可用指標 (用於驗證)
MONTHLY_REV_ALLOWED = frozenset({
    'monthly_rev_current',
    'revenue_mom', 'revenue_yoy_monthly', 'revenue_ytd_yoy',
    'monthly_rev_3m_avg', 'monthly_rev_12m_avg',
    'monthly_rev_3m_cumulative', 'monthly_rev_12m_cumulative',
    'monthly_rev_12m_total_yoy', 'monthly_rev_3m_cum_yoy', 'monthly_rev_12m_cum_yoy',
    'monthly_rev_ytd', 'monthly_rev_ytd_yoy',
})

async def get_monthly_revenue(stock_code: str, metrics: List[str], currency: str,
                              period_type: str, period_count: int) -> Dict[str, Any]:
    """月營收分析 — 自訂 async 函式，取季度 Revenue 展開為月度 row。

    回傳格式: 每月一筆 row，period='YYYYMM'。
    非台股: 季度 Revenue / 3 均分到每月。
    """
    start_time = time.perf_counter()
    _validate_currency(currency)

    requested = list(dict.fromkeys(metrics))
    invalid = set(requested) - MONTHLY_REV_ALLOWED
    if invalid:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f'Invalid metrics: {invalid}')

    # ── 取季度 Revenue ──
    # 需要足夠歷史 (YoY 需要去年同月, 12M 累計需要更多)
    _MIN_Q_FETCH = max(period_count // 3 + 8, 20)  # 至少多取 2 年 buffer
    pt_str = f'IQ_{period_type}-{_MIN_Q_FETCH}'
    sp_mnemonics = {'IQ_TOTAL_REV'} | META_API_KEYS

    try:
        raw_data = await _fetch_chunked(stock_code, sp_mnemonics, currency, pt_str)
    except HTTPException:
        raise
    except Exception as e:
        await _logger.log_and_raise(e, error_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    if not raw_data:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail='No data found')

    # ── Step 1: 季度 → 月度展開 ──
    Q_MONTHS = {'1': ['01','02','03'], '2': ['04','05','06'],
                '3': ['07','08','09'], '4': ['10','11','12']}
    mm: Dict[str, float] = {}  # key='YYYYMM', val=monthly_rev

    for r in raw_data:
        y_raw = r.get('IQ_CAL_Y') or r.get('IQ_FY')
        q_raw = r.get('IQ_CAL_Q') or r.get('IQ_FQ')
        if y_raw is None or q_raw is None:
            continue
        try:
            ys = str(int(str(y_raw).replace('Q', '').strip()))
            qs = str(q_raw).replace('Q', '').strip()
            v = _to_f(r.get('IQ_TOTAL_REV')) / 3.0
            for m in Q_MONTHS.get(qs, []):
                mm[f'{ys}{m}'] = v
        except Exception:
            pass

    sorted_months = sorted(mm.keys())
    if not sorted_months:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail='No revenue data found')

    # ── Step 2: 滾動 N 月取值 ──
    def _rolling(end_key: str, n: int) -> List[float]:
        try:
            edt = datetime.strptime(end_key, '%Y%m')
            return [mm[k] for off in range(n) if (k := (edt - relativedelta(months=off)).strftime('%Y%m')) in mm]
        except Exception:
            return []

    # ── Step 3: YTD 累計 ──
    ytd_map: Dict[str, float] = {}
    for mk in sorted_months:
        yr = mk[:4]
        mo = int(mk[4:6])
        ytd_map[mk] = sum(mm.get(f'{yr}{m_i:02d}', 0.0) for m_i in range(1, mo + 1))

    # ── Step 4: 組裝月度 row ──
    # 只取最新 period_count 個月
    output_months = sorted_months[-period_count:] if len(sorted_months) > period_count else sorted_months

    data: List[Dict[str, Any]] = []
    for mk in output_months:
        out: Dict[str, Any] = {
            'identifier': stock_code,
            'calendar_year': mk[:4],
            'calendar_month': mk[4:6],  # '01'~'12'
        }

        cv = mm.get(mk, 0.0)

        for m in requested:
            if m == 'monthly_rev_current':
                out[m] = str(cv)

            elif m == 'revenue_mom' or m == 'monthly_rev_mom':
                # MoM: 跟 3 個月前比 (非台股同季值相同，需跨季比較才有意義)
                try:
                    prev_key = (datetime.strptime(mk, '%Y%m') - relativedelta(months=3)).strftime('%Y%m')
                    pv = mm.get(prev_key, 0.0)
                    out[m] = str(_safe_div((cv - pv) * 100, pv)) if cv > 0 and pv > 0 else None
                except Exception:
                    out[m] = None

            elif m == 'revenue_yoy_monthly' or m == 'monthly_rev_yoy':
                # YoY: 跟去年同月比
                prev_key = f'{int(mk[:4]) - 1}{mk[4:6]}'
                pv = mm.get(prev_key, 0.0)
                out[m] = str(_safe_div((cv - pv) * 100, pv)) if cv > 0 and pv > 0 else None

            elif m == 'revenue_ytd_yoy' or m == 'monthly_rev_ytd_yoy':
                c_ytd = ytd_map.get(mk, 0.0)
                prev_key = f'{int(mk[:4]) - 1}{mk[4:6]}'
                p_ytd = ytd_map.get(prev_key, 0.0)
                out[m] = str(_safe_div((c_ytd - p_ytd) * 100, p_ytd)) if c_ytd > 0 and p_ytd > 0 else None

            elif m == 'monthly_rev_3m_avg':
                vals = _rolling(mk, 3)
                out[m] = str(sum(vals) / len(vals)) if vals else None

            elif m == 'monthly_rev_12m_avg':
                vals = _rolling(mk, 12)
                out[m] = str(sum(vals) / len(vals)) if vals else None

            elif m == 'monthly_rev_3m_cumulative':
                vals = _rolling(mk, 3)
                out[m] = str(sum(vals)) if vals else None

            elif m == 'monthly_rev_12m_cumulative':
                vals = _rolling(mk, 12)
                out[m] = str(sum(vals)) if vals else None

            elif m == 'monthly_rev_12m_total_yoy':
                vals_12 = _rolling(mk, 12)
                s12 = sum(vals_12) if len(vals_12) == 12 else 0.0
                prev_12_key = (datetime.strptime(mk, '%Y%m') - relativedelta(years=1)).strftime('%Y%m')
                vals_12_prev = _rolling(prev_12_key, 12)
                s12p = sum(vals_12_prev) if len(vals_12_prev) == 12 else 0.0
                out[m] = str(_safe_div((s12 - s12p) * 100, s12p)) if s12 > 0 and s12p > 0 else None

            elif m == 'monthly_rev_3m_cum_yoy':
                vals_3 = _rolling(mk, 3)
                s3 = sum(vals_3) if len(vals_3) == 3 else 0.0
                prev_3_key = (datetime.strptime(mk, '%Y%m') - relativedelta(years=1)).strftime('%Y%m')
                vals_3_prev = _rolling(prev_3_key, 3)
                s3p = sum(vals_3_prev) if len(vals_3_prev) == 3 else 0.0
                out[m] = str(_safe_div((s3 - s3p) * 100, s3p)) if s3 > 0 and s3p > 0 else None

            elif m == 'monthly_rev_12m_cum_yoy':
                # same as 12m_total_yoy
                vals_12 = _rolling(mk, 12)
                s12 = sum(vals_12) if len(vals_12) == 12 else 0.0
                prev_12_key = (datetime.strptime(mk, '%Y%m') - relativedelta(years=1)).strftime('%Y%m')
                vals_12_prev = _rolling(prev_12_key, 12)
                s12p = sum(vals_12_prev) if len(vals_12_prev) == 12 else 0.0
                out[m] = str(_safe_div((s12 - s12p) * 100, s12p)) if s12 > 0 and s12p > 0 else None

            elif m == 'monthly_rev_ytd':
                out[m] = str(ytd_map.get(mk, 0.0))

        data.append(out)

    return {
        'success': True,
        'message': f'monthly_revenue retrieved ({len(data)} months)',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': data,
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Calculator: 股息分析 (PayoutRatio / CashDVDYield / 連續配息 / 基本面成長率)
# ═══════════════════════════════════════════════════════════════════════════════

def _calc_dividend_analysis(data: List[Dict], yearly_close: Dict[int,float] = None, **_):
    """股息分析: PayoutRatio / CashDVDYield / 連續配息 / 基本面成長率
    yearly_close: {year: year_end_close_price} — 由 get_dividend_analysis 並行取得日股價後傳入
    """
    data.sort(key=lambda x: _parse_date(x.get(_JOIN_KEY,'')))
    if yearly_close is None:
        yearly_close = {}

    # ── Step 1: 建立年度 dict ──
    yearly_div: Dict[int,float] = {}   # {year: total_dividend_per_share}
    yearly_eps: Dict[int,float] = {}   # {year: basic_eps}
    yearly_roe: Dict[int,float] = {}   # {year: roe_%}

    for i, r in enumerate(data):
        yr = _extract_year(r)
        if yr is None:
            continue

        div_v = _to_f(r.get('IQ_DIV_SHARE'))
        eps_v = _to_f(r.get('IQ_BASIC_EPS_EXCL'))
        ni = _ni_comp(r)
        te = _to_f(r.get('IQ_TOTAL_EQUITY'))
        prev_te = _to_f(data[i-1].get('IQ_TOTAL_EQUITY')) if i > 0 else te
        avg_te = (te + prev_te) * 0.5

        if div_v != 0.0:
            yearly_div.setdefault(yr, 0.0)
            yearly_div[yr] += div_v
        if eps_v != 0.0:
            yearly_eps[yr] = eps_v
        roe_v = _safe_div(ni * 100, avg_te)
        if abs(roe_v) > 1e-9:
            yearly_roe[yr] = roe_v

    # ── Step 2: 計算 PayoutRatio (年度) ──
    yearly_payout: Dict[int,float] = {}
    for yr, div_val in yearly_div.items():
        prev_eps = yearly_eps.get(yr - 1)
        if prev_eps and abs(prev_eps) > 1e-9:
            yearly_payout[yr] = (div_val / prev_eps) * 100.0

    # ── Step 3: CashDVDYield_byYear = DPS / 年底收盤價 × 100 ──
    yearly_yield: Dict[int,float] = {}
    for yr, div_val in yearly_div.items():
        close = yearly_close.get(yr, 0.0)
        if close > 0:
            yearly_yield[yr] = _safe_div(div_val * 100, close)

    # ── Step 3b: CashDVDYield 5Y rolling average ──
    yearly_yield_5y_avg: Dict[int,float] = {}
    for yr in sorted(yearly_yield.keys()):
        vals = [yearly_yield[y] for y in range(yr - 4, yr + 1) if y in yearly_yield]
        if vals:
            yearly_yield_5y_avg[yr] = sum(vals) / len(vals)

    # ── Step 4: CashDividend YoY ──
    yearly_div_yoy: Dict[int,float] = {}
    sorted_years = sorted(yearly_div.keys())
    for yr in sorted_years:
        prev_div = yearly_div.get(yr - 1)
        curr_div = yearly_div[yr]
        if prev_div is not None:
            if curr_div >= 0 and prev_div > 0:
                yearly_div_yoy[yr] = (curr_div / prev_div - 1.0) * 100.0
            elif curr_div == 0 and prev_div == 0:
                yearly_div_yoy[yr] = 0.0
            elif prev_div == 0:
                yearly_div_yoy[yr] = 100.0

    # ── Step 5: 連續配息成長/衰退年數 ──
    consec_growth = 0
    consec_decline = 0
    if yearly_div_yoy:
        for yr in sorted(yearly_div_yoy.keys(), reverse=True):
            if yearly_div_yoy[yr] > 0:
                consec_growth += 1
            else:
                break
        for yr in sorted(yearly_div_yoy.keys(), reverse=True):
            if yearly_div_yoy[yr] < 0:
                consec_decline += 1
            else:
                break

    # ── Step 6: FundamentalGrowthRate ──
    latest_payout_raw = 0.0
    if yearly_payout:
        latest_yr = max(yearly_payout.keys())
        lp = yearly_payout[latest_yr]
        latest_payout_raw = lp if 0 < lp < 100.0 else 100.0

    roe_recent_5y: List[float] = []
    if yearly_roe:
        recent_years = sorted(yearly_roe.keys(), reverse=True)[:5]
        roe_recent_5y = [yearly_roe[y] for y in recent_years if yearly_roe[y] > 0]

    avg_roe = (sum(roe_recent_5y) / len(roe_recent_5y)) if roe_recent_5y else 0.0
    max_roe = max(roe_recent_5y) if roe_recent_5y else 0.0
    min_roe = min(roe_recent_5y) if roe_recent_5y else 0.0

    retention = 1.0 - (latest_payout_raw / 100.0)
    fgr_val = retention * (avg_roe / 100.0) * 100.0
    fgr_opt = retention * (max_roe / 100.0) * 100.0
    fgr_pes = retention * (min_roe / 100.0) * 100.0

    # ── Step 7: 寫入每筆 row ──
    for r in data:
        yr = _extract_year(r)

        r['CUSTOM_TOTAL_CASH_DVD'] = str(yearly_div.get(yr, 0.0)) if yr else '0.0'
        r['CUSTOM_PAYOUT_RATIO'] = str(yearly_payout.get(yr, 0.0)) if yr else '0.0'

        if yr:
            pr_vals = [yearly_payout[y] for y in range(yr - 4, yr + 1) if y in yearly_payout]
            r['CUSTOM_PAYOUT_RATIO_AVG_5Y'] = str(sum(pr_vals) / len(pr_vals)) if pr_vals else '0.0'
        else:
            r['CUSTOM_PAYOUT_RATIO_AVG_5Y'] = '0.0'

        r['CUSTOM_CASH_DVD_YIELD_YEARLY'] = str(yearly_yield.get(yr, 0.0)) if yr else '0.0'
        r['CUSTOM_CASH_DVD_YIELD_5Y_AVG'] = str(yearly_yield_5y_avg.get(yr, 0.0)) if yr else '0.0'
        r['CUSTOM_CASH_DVD_YOY'] = str(yearly_div_yoy.get(yr, 0.0)) if yr else '0.0'
        r['CUSTOM_CONSEC_DVD_GROWTH'] = str(consec_growth)
        r['CUSTOM_CONSEC_DVD_DECLINE'] = str(consec_decline)
        r['CUSTOM_FGR'] = str(fgr_val)
        r['CUSTOM_FGR_OPTIMISM'] = str(fgr_opt)
        r['CUSTOM_FGR_PESSIMISM'] = str(fgr_pes)


# Calculator 註冊
_CALCULATORS['dividend_analysis'] = _calc_dividend_analysis


# ═══════════════════════════════════════════════════════════════════════════════
# Public: 股息分析
# ═══════════════════════════════════════════════════════════════════════════════
async def get_dividend_analysis(stock_code: str, metrics: List[str], currency: str,
                                period_type: str, period_count: int) -> Dict[str, Any]:
    """股息分析 — 自定義 async 函式，並行取財報 + 日股價以計算殖利率"""
    start_time = time.perf_counter()
    _validate_currency(currency)

    cfg = REPORT_REGISTRY['dividend_analysis']
    requested = list(dict.fromkeys(metrics))
    invalid = set(requested) - cfg.allowed
    if invalid:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f'Invalid metrics: {invalid}')

    period_str = f'IQ_{period_type}-{period_count}'
    sp_needed = cfg.deps | {_JOIN_KEY, 'IQ_FY', 'IQ_CAL_Y'}

    # 並行取: 1) 財報(FY)  2) 日股價
    now = datetime.now()
    end_date = now.strftime('%m/%d/%Y')
    start_date = (now - timedelta(days=365 * period_count + 30)).strftime('%m/%d/%Y')
    mkt_props = {
        'startDate': start_date, 'endDate': end_date,
        'currencyId': currency, 'frequency': 'Daily',
        'currencyConversionModeId': 'HISTORICAL',
    }

    fin_t = _fetch_chunked(stock_code, sp_needed, currency, period_str)
    pricing_t = _client.request('get_pricing_info_time_series', {
        'identifiers': [stock_code], 'properties': mkt_props,
    })

    results = await asyncio.gather(fin_t, pricing_t, return_exceptions=True)

    fin_data = results[0] if isinstance(results[0], list) else []

    # 解析日股價 → 取每年最後交易日收盤價
    mkt_raw = []
    res1 = results[1]
    if isinstance(res1, list):
        mkt_raw.extend(res1)
    elif isinstance(res1, dict) and 'data' in res1:
        mkt_raw.extend(res1['data'])

    daily: Dict[str, Dict] = {}
    for row in mkt_raw:
        ds = row.get('date') or row.get('pricingDate') or row.get('asOfDate')
        dt = _parse_date(ds)
        if dt.year == 1:
            continue
        dk = dt.strftime('%Y-%m-%d')
        daily.setdefault(dk, {'_dt': dt}).update(row)

    # 年底取樣: 取每年最後一個交易日收盤價
    yearly_close: Dict[int, float] = {}
    yearly_last_dt: Dict[int, Any] = {}
    for dk, row in daily.items():
        dt = row['_dt']
        yr = dt.year
        close = _to_f(row.get('IQ_CLOSEPRICE') or row.get('IQ_CLOSEPRICE_ADJ'))
        if close <= 0:
            continue
        if yr not in yearly_last_dt or dt > yearly_last_dt[yr]:
            yearly_last_dt[yr] = dt
            yearly_close[yr] = close

    # 呼叫 calculator
    if fin_data:
        _calc_dividend_analysis(fin_data, yearly_close=yearly_close)

    # 格式化輸出
    _FGR_KEYS = frozenset({
        'fundamental_growth_rate', 'fundamental_growth_rate_optimism',
        'fundamental_growth_rate_pessimism',
    })
    _LATEST_ONLY = frozenset({
        'payout_ratio_avg_5y', 'cash_dvd_yield_5y_avg',
        'consecutive_dividend_growth', 'consecutive_dividend_decline',
    })
    ts_metrics = [m for m in requested if m not in _LATEST_ONLY and m not in _FGR_KEYS]
    latest_metrics = [m for m in requested if m in _LATEST_ONLY]
    fgr_metrics = [m for m in requested if m in _FGR_KEYS]

    # 找最新年
    latest_yr = None
    for r in fin_data:
        yr_val = _extract_year(r)
        if yr_val is not None and (latest_yr is None or yr_val > latest_yr):
            latest_yr = yr_val

    out_data: List[Dict[str, Any]] = []
    for r in fin_data:
        row_yr = _extract_year(r)
        is_latest = (row_yr == latest_yr)

        out: Dict[str, Any] = {
            'identifier': r.get('Identifier', stock_code),
            'calendar_year': r.get('IQ_CAL_Y') or r.get('IQ_FY'),
        }
        has_ts = False
        for m in ts_metrics:
            sp = cfg.user_to_sp.get(m)
            if sp:
                out[m] = _clean(r.get(sp))
                has_ts = True
        if is_latest:
            for m in latest_metrics:
                sp = cfg.user_to_sp.get(m)
                if sp:
                    out[m] = _clean(r.get(sp))
        if has_ts or is_latest:
            out_data.append(out)

    # ── FGR: PHP 用 date('Y') 當年度，獨立輸出一筆 ──
    if fgr_metrics and fin_data:
        current_year = datetime.now().year
        fgr_row: Dict[str, Any] = {
            'identifier': fin_data[0].get('Identifier', stock_code),
            'calendar_year': str(current_year),
        }
        for m in fgr_metrics:
            sp = cfg.user_to_sp.get(m)
            if sp:
                fgr_row[m] = _clean(fin_data[-1].get(sp))
        out_data.append(fgr_row)

    return {
        'success': True,
        'message': f'dividend_analysis retrieved ({period_type}-{period_count})',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': out_data,
    }
