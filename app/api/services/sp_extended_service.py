from __future__ import annotations
from fastapi import HTTPException, status
from typing import List, Dict, Any, Set
from datetime import datetime
import time, asyncio, math

from app.api.services.sp_financials_service import (
    _to_f, _safe_div, _parse_date, _clean, _validate_currency,
    _execute_report, _fetch_chunked, _fetch_pricing, _fetch_api, _match_price,
    _client, _JOIN_KEY, _logger,
)
from app.api.services.sp_financials_config import (
    META_MAP, META_API_KEYS, PRICING_METRIC, REPORT_REGISTRY,
    SUPPORTED_CURRENCIES, ReportConfig,
)

# ── 延伸財報分析 (TTM / ForRating / YearPlusLatestQ / EV) ──
EXTENDED_FINANCIAL_METRICS = (
    ('operating_earning_ttm',       'CUSTOM_OP_EARNING_TTM',       False),
    ('interest_coverage_rating',    'CUSTOM_ICR_RATING',           False),
    ('ebitda_op_per_share',         'CUSTOM_EBITDA_OP_PS',         False),
    ('payout_ratio_adj_q',          'CUSTOM_PAYOUT_ADJ_Q',         False),
    ('pl_parent_ttm_growth',        'CUSTOM_PL_PARENT_TTM_GR',     False),
    ('op_ttm_growth_history',       'CUSTOM_OP_TTM_GR_HIST',       False),
    ('bvps_year_plus_latest_q',     'CUSTOM_BVPS_YEAR_PLUS_LQ',    False),
    ('eps_year_plus_latest_q',      'CUSTOM_EPS_YEAR_PLUS_LQ',     False),
    ('profit_cont_yr_plus_lq',      'CUSTOM_PROFIT_CONT_YR_LQ',    False),
    ('ev_to_ebitda',                'CUSTOM_EV_TO_EBITDA',          False),
    ('normalized_eps_ttm',          'CUSTOM_NORMALIZED_EPS_TTM',    False),
    ('basic_eps_ttm',               'CUSTOM_BASIC_EPS_TTM',         False),
)
EXTENDED_FINANCIAL_DEPS = frozenset({
    'IQ_OPER_INC', 'IQ_EBT', 'IQ_INTEREST_EXP', 'IQ_EBIT', 'IQ_DA_CF',
    'IQ_ACCUM_AMORT_GW',
    'IQ_NI_COMPANY', 'IQ_NI_AVAIL_INCL', 'IQ_BASIC_EPS_EXCL', 'IQ_BV_SHARE',
    'IQ_DIV_SHARE', 'IQ_EBITDA', 'IQ_CASH_EQUIV', 'IQ_LT_DEBT',
    'IQ_SR_BONDS_NOTES', 'IQ_SUB_BONDS_NOTES', 'IQ_CURRENT_PORT_DEBT',
    'IQ_MI', 'IQ_PREF_EQUITY', 'IQ_ST_INVEST', 'IQ_TOTAL_REV',
    'IQ_EPS_NORM',
})

# ── 彙總計算 (應收/應付/長短期金融投資) ──
AGGREGATE_BS_METRICS = (
    ('total_receivables_agg',   'IQ_TOTAL_RECEIV',  True),
    ('total_payables_agg',      'IQ_AP',            True),
    ('lt_financial_invest_agg', 'IQ_LT_INVEST',     True),
    ('st_financial_invest_agg', 'IQ_ST_INVEST',     True),
)
AGGREGATE_BS_DEPS = frozenset()

# ── 進階財務比率延伸指標 (Advanced Ratios Extension) ──
ADVANCED_EXT_METRICS = (
    ('long_term_financial_debts',   'CUSTOM_LT_FIN_DEBTS',           False),
    ('financial_debt_burden',       'CUSTOM_FIN_DEBT_BURDEN',        False),
    ('lt_debt_inc_dec',             'CUSTOM_LT_DEBT_INC_DEC',       False),
    ('total_capital',               'CUSTOM_TOTAL_CAPITAL',          False),
    ('return_on_total_capital',     'CUSTOM_RETURN_ON_TOTAL_CAP',   False),
    ('profit_loss_parent_combined', 'CUSTOM_PL_PARENT_COMBINED',    False),
    ('oper_profit_alt',             'CUSTOM_OPER_PROFIT_ALT',       False),
    ('gross_profit_operations',     'CUSTOM_GP_OPERATIONS',          False),
    ('ncav_graham',                 'CUSTOM_NCAV_GRAHAM',            False),
    ('current_ratio_yoy_ppt',      'CUSTOM_CURRENT_RATIO_YOY_PPT', False),
    ('depr_to_gp',                  'CUSTOM_DEPR_TO_GP',             False),
    ('depr_to_rev',                 'CUSTOM_DEPR_TO_REV',            False),
    ('ebitda_op_margin',            'CUSTOM_EBITDA_OP_MARGIN',       False),
    ('non_oper_to_rev',             'CUSTOM_NON_OPER_TO_REV',        False),
    ('oper_cost_ratio',             'CUSTOM_OPER_COST_RATIO',        False),
)
ADVANCED_EXT_DEPS = frozenset({
    'IQ_TOTAL_REV', 'IQ_OPER_INC', 'IQ_EBT', 'IQ_NI_AVAIL_INCL', 'IQ_NI_COMPANY',
    'IQ_GP', 'IQ_EBIT', 'IQ_TOTAL_CA', 'IQ_TOTAL_CL', 'IQ_TOTAL_LIAB',
    'IQ_TOTAL_EQUITY', 'IQ_LT_DEBT', 'IQ_SR_BONDS_NOTES', 'IQ_SUB_BONDS_NOTES',
    'IQ_ST_DEBT', 'IQ_CURRENT_PORT_DEBT',
    'IQ_TOTAL_DEBT_ISSUED', 'IQ_TOTAL_DEBT_REPAID',
    'IQ_BASIC_EPS_EXCL',
    'IQ_DA_CF', 'IQ_COST_REV',
    'IQ_RETURN_CAPITAL',
})

# ── 註冊到 REPORT_REGISTRY ──
REPORT_REGISTRY['extended_financial'] = ReportConfig(EXTENDED_FINANCIAL_METRICS, EXTENDED_FINANCIAL_DEPS)
REPORT_REGISTRY['aggregate_bs'] = ReportConfig(AGGREGATE_BS_METRICS, AGGREGATE_BS_DEPS)
REPORT_REGISTRY['advanced_ext'] = ReportConfig(ADVANCED_EXT_METRICS, ADVANCED_EXT_DEPS)

from app.utils.error_logger import ErrorLogger
from app.adapters.spgmi_client import SPGMIClient

_ext_logger = ErrorLogger(service_name='sp_extended')
_ext_client = SPGMIClient()


# ── 共用 helper ──

def _ni_comp(row: Dict) -> float:
    """取歸母淨利 (IQ_NI_COMPANY fallback IQ_NI_AVAIL_INCL)"""
    return _to_f(row.get('IQ_NI_COMPANY')) if row.get('IQ_NI_COMPANY') is not None else _to_f(row.get('IQ_NI_AVAIL_INCL'))

# Public: 延伸財報分析 (TTM / ForRating / YearPlusLatestQ / EV)
async def get_extended_financial(stock_code: str, metrics: List[str], currency: str,
                                 period_type: str, period_count: int) -> Dict[str, Any]:
    """延伸財報分析 — 並行取 FQ + FY + 市值，計算 10 項指標"""
    start_time = time.perf_counter()
    _validate_currency(currency)

    cfg = REPORT_REGISTRY['extended_financial']
    requested = list(dict.fromkeys(metrics))
    invalid = set(requested) - cfg.allowed
    if invalid:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f'Invalid metrics: {invalid}')

    # ---- 並行取數據：CQ-40 + CY-10 + 日市值 ----
    # 重要：PHP 計算指標全部用 CY/CQ (曆年/曆季) 數據，不用 FY/FQ
    # CQ-40: pl_parent_ttm_growth 用最早年份Q加總作為分母，需要完整歷史
    sp_needed = cfg.deps | {_JOIN_KEY, 'IQ_FY', 'IQ_FQ', 'IQ_CAL_Y', 'IQ_CAL_Q'}
    fq_t = _fetch_chunked(stock_code, sp_needed, currency, 'IQ_CQ-40')
    fy_t = _fetch_chunked(stock_code, sp_needed, currency, 'IQ_CY-10')

    now = datetime.now()
    mkt_start = now.replace(year=now.year - 11).strftime('%m/%d/%Y')
    mkt_end = now.strftime('%m/%d/%Y')
    mkt_props = {
        'startDate': mkt_start, 'endDate': mkt_end,
        'currencyId': currency, 'frequency': 'Daily',
        'currencyConversionModeId': 'HISTORICAL',
    }
    mkt_t = _client.request('get_market_info_time_series', {
        'identifiers': [stock_code], 'properties': mkt_props,
    })

    results = await asyncio.gather(fq_t, fy_t, mkt_t, return_exceptions=True)
    fq_data = results[0] if isinstance(results[0], list) else []
    fy_data = results[1] if isinstance(results[1], list) else []

    # ---- 解析年底市值 (for EV_To_EBITDA) ----
    mkt_raw = []
    res2 = results[2]
    if isinstance(res2, list):
        mkt_raw.extend(res2)
    elif isinstance(res2, dict) and 'data' in res2:
        mkt_raw.extend(res2['data'])

    yearly_mktcap: Dict[int, float] = {}
    yearly_last_dt: Dict[int, Any] = {}
    for row in mkt_raw:
        ds = row.get('date') or row.get('pricingDate') or row.get('asOfDate')
        dt = _parse_date(ds)
        if dt.year <= 1:
            continue
        mc = _to_f(row.get('IQ_MARKETCAP'))
        if mc <= 0:
            continue
        yr = dt.year
        if yr not in yearly_last_dt or dt > yearly_last_dt[yr]:
            yearly_last_dt[yr] = dt
            yearly_mktcap[yr] = mc

    # ---- helper: 解析 year/quarter ----
    def _yr(r):
        """PHP 用 CY (曆年)，優先取 IQ_CAL_Y"""
        v = r.get('IQ_CAL_Y') or r.get('IQ_FY')
        if v is None: return None
        try: return int(str(v).replace('Q','').strip())
        except Exception: return None

    def _qr(r):
        """PHP 用 CQ (曆季)，優先取 IQ_CAL_Q"""
        v = r.get('IQ_CAL_Q') or r.get('IQ_FQ')
        if v is None: return None
        try: return str(v).replace('Q','').strip()
        except Exception: return None

    def _is_q(r):
        return _qr(r) is not None

    # ---- 排序 ----
    fq_data.sort(key=lambda x: _parse_date(x.get(_JOIN_KEY, '')))
    fy_data.sort(key=lambda x: _parse_date(x.get(_JOIN_KEY, '')))

    # ---- 建立年度字典 (from FY data) ----
    yearly_oi: Dict[int, float] = {}       # OperatingIncome by year
    yearly_ni: Dict[int, float] = {}       # NI parent by year
    yearly_bv: Dict[int, float] = {}       # BookValue_PerShare by year
    yearly_eps: Dict[int, float] = {}      # BasicEPS by year
    yearly_profit: Dict[int, float] = {}   # ProfitLoss (= NI) by year (for ProfitCont)
    yearly_div: Dict[int, float] = {}      # DividendPerShare by year
    yearly_ebitda: Dict[int, float] = {}   # EBITDA by year

    for r in fy_data:
        yr = _yr(r)
        if yr is None:
            continue
        yearly_oi[yr] = _to_f(r.get('IQ_OPER_INC'))
        ni_c = _to_f(r.get('IQ_NI_COMPANY')) if r.get('IQ_NI_COMPANY') is not None else _to_f(r.get('IQ_NI_AVAIL_INCL'))
        yearly_ni[yr] = ni_c
        yearly_bv[yr] = _to_f(r.get('IQ_BV_SHARE'))
        yearly_eps[yr] = _to_f(r.get('IQ_BASIC_EPS_EXCL'))
        yearly_profit[yr] = ni_c
        yearly_div[yr] = _to_f(r.get('IQ_DIV_SHARE'))
        yearly_ebitda[yr] = _to_f(r.get('IQ_EBITDA'))

    # ---- 建立季度 list (from FQ data) ----
    q_oi_vals: List[float] = []            # for TTM rolling
    q_ni_vals: List[float] = []
    q_eps_vals: List[float] = []
    q_norm_eps_vals: List[float] = []      # NormalizedEPS for TTM
    q_bv_vals: List[float] = []
    q_profit_vals: List[float] = []
    q_periods: List[tuple] = []            # (year, quarter_str)

    for r in fq_data:
        yr = _yr(r)
        qs = _qr(r)
        if yr is None or qs is None:
            continue
        q_periods.append((yr, qs))
        q_oi_vals.append(_to_f(r.get('IQ_OPER_INC')))
        ni_c = _to_f(r.get('IQ_NI_COMPANY')) if r.get('IQ_NI_COMPANY') is not None else _to_f(r.get('IQ_NI_AVAIL_INCL'))
        q_ni_vals.append(ni_c)
        q_eps_vals.append(_to_f(r.get('IQ_BASIC_EPS_EXCL')))
        q_norm_eps_vals.append(_to_f(r.get('IQ_EPS_NORM')))
        q_bv_vals.append(_to_f(r.get('IQ_BV_SHARE')))
        q_profit_vals.append(ni_c)

    # ---- PayoutRatio 年度計算 (PHP: DPS[yr] / EPS[yr-1] × 100) ----
    yearly_payout: Dict[int, float] = {}
    for yr, div_val in yearly_div.items():
        prev_eps = yearly_eps.get(yr - 1)
        if prev_eps and abs(prev_eps) >= 1e-9 and abs(div_val) >= 1e-9:
            yearly_payout[yr] = (div_val / prev_eps) * 100.0

    # ---- 最新有效 PayoutRatio (PHP: PayoutRatio_Adj_Ext_Quarterly) ----
    payout_adj_val = 0.0
    if yearly_payout:
        sorted_yrs = sorted(yearly_payout.keys())
        last_yr = sorted_yrs[-1]
        current_year = now.year
        if last_yr == current_year and yearly_payout.get(last_yr, 0.0) == 0.0:
            # 若當年度 PayoutRatio 為空，取前一年
            if last_yr - 1 in yearly_payout:
                payout_adj_val = yearly_payout[last_yr - 1]
        else:
            payout_adj_val = yearly_payout[last_yr]

    # ---- EV_To_EBITDA: MarketValueOfDebts 計算 ----
    # PHP: MVD = LT_FIN_DEBTS + NoncontrollingInterests + PreferenceShare - Cash - ST_Invest
    # PHP: EV = MarketCap + MVD
    # PHP: EV_To_EBITDA = EV / EBITDA
    def _compute_ev_to_ebitda_for_year(yr, r_data):
        mc = yearly_mktcap.get(yr, 0.0)
        if mc <= 0:
            return None
        lt_debt = _to_f(r_data.get('IQ_LT_DEBT'))
        sr = _to_f(r_data.get('IQ_SR_BONDS_NOTES'))
        sub = _to_f(r_data.get('IQ_SUB_BONDS_NOTES'))
        cur_port = _to_f(r_data.get('IQ_CURRENT_PORT_DEBT'))
        lt_fin_debts = lt_debt + sr + sub + cur_port
        mi = _to_f(r_data.get('IQ_MI'))
        pref = _to_f(r_data.get('IQ_PREF_EQUITY'))
        cash = _to_f(r_data.get('IQ_CASH_EQUIV'))
        st_invest = _to_f(r_data.get('IQ_ST_INVEST'))
        mvd = lt_fin_debts + mi + pref - cash - st_invest
        ev = mc + mvd
        ebitda = _to_f(r_data.get('IQ_EBITDA'))
        if abs(ebitda) < 1e-9:
            return None
        return ev / ebitda

    # ---- YearPlusLatestQ 計算 ----
    # PHP 22741-22775: 遍歷 BookValue_PerShare_Period / BasicEarningsLossPerShare 的
    # 合併資料(含年度+季度 key)。年度 key 直接取值，季度 key 檢查該年是否有年度 key。
    # 非台股的 S&P 中間服務返回的資料中，年度和季度 key 混在一起。
    # PHP 對每個帳號獨立做 $use_periods 檢查。
    #
    # 重點：PHP 是從 *同一份數據* 中檢查年份 key 是否存在，
    # 而 UA 分開取 FQ 和 FY 數據。為了匹配 PHP 的行為：
    # - 從 FQ + FY 建立合併期間 key 集合
    # - 檢查 "YYYY" (純年份) 是否出現在 FY 數據中

    # 建立各帳號的季度 period -> value 映射 (模擬 PHP $use_data)
    # 重點：PHP 的 S&P 中間服務只有季度數據 ("2025Q1" 等)，沒有年度 key ("2025")
    # 所以 YearPlusLatestQ 的 !in_array($use_year, $use_periods) 檢查
    # 對最新年份永遠為 true → 永遠觸發 Q fallback
    # 因此這裡不能加入 FY 年度數據，否則會產生假的年度 key

    # BV 只用 FQ 季度數據
    combined_bv: Dict[str, float] = {}
    for idx_fq, r_fq_item in enumerate(fq_data):
        y = _yr(r_fq_item)
        q = _qr(r_fq_item)
        if y is not None and q is not None:
            combined_bv[f"{y}Q{q}"] = _to_f(r_fq_item.get('IQ_BV_SHARE'))

    # EPS 只用 FQ 季度數據
    combined_eps: Dict[str, float] = {}
    for idx_fq, r_fq_item in enumerate(fq_data):
        y = _yr(r_fq_item)
        q = _qr(r_fq_item)
        if y is not None and q is not None:
            combined_eps[f"{y}Q{q}"] = _to_f(r_fq_item.get('IQ_BASIC_EPS_EXCL'))

    # NI (歸屬母公司淨利) 只用 FQ 季度數據 - for pl_parent_ttm_growth
    combined_ni: Dict[str, float] = {}
    for idx_fq, r_fq_item in enumerate(fq_data):
        y = _yr(r_fq_item)
        q = _qr(r_fq_item)
        if y is not None and q is not None:
            ni_v = _to_f(r_fq_item.get('IQ_NI_COMPANY')) if r_fq_item.get('IQ_NI_COMPANY') is not None else _to_f(r_fq_item.get('IQ_NI_AVAIL_INCL'))
            combined_ni[f"{y}Q{q}"] = ni_v


    # ProfitLossFromContinuingOperations (繼續營業利益) - for profit_cont_yr_plus_lq
    # PHP source: ProfitLossFromContinuingOperations → 只有台股有數據 (ua_cronjob 本地數據)
    # 非台股 S&P API 沒有對應 mnemonic，PHP 也回傳空陣列
    # 所以非台股的 profit_cont_yr_plus_lq 應為 null
    combined_cont_ops: Dict[str, float] = {}  # 非台股永遠為空

    def _calc_year_plus_latest_q(combined_data: Dict[str, float], use_latest_value_for_fallback: bool) -> Dict[int, float]:
        """
        PHP 22741-22775 邏輯:
        - ksort data
        - 遍歷: 非Q → annual value; Q → 檢查該年是否有 annual key
        - 如果有年份沒有 annual: use_last_period = 最後一個沒有 annual 的 Q
        - Fallback: BVPS → ksort + array_pop (最新值); EPS/Profit → 最近4Q加總
        """
        sorted_keys = sorted(combined_data.keys())  # ksort
        all_keys_set = set(sorted_keys)
        value: Dict[int, float] = {}
        use_last_period = None
        use_quarter_data: Dict[str, float] = {}
        current_year = datetime.now().year

        for k in sorted_keys:
            use_year_str = k[:4]
            try:
                use_year_int = int(use_year_str)
            except ValueError:
                continue
            if use_year_int < current_year - 10:
                continue
            if 'Q' not in k:
                # 年度 key
                value[use_year_int] = combined_data[k]
            else:
                # 季度 key: 檢查該年是否有年度 key
                if use_year_str not in all_keys_set:
                    use_last_period = k
                use_quarter_data[k] = combined_data[k]

        if use_last_period:
            last_yr_int = int(use_last_period[:4])
            if use_latest_value_for_fallback:
                # BVPS: PHP 用 ksort + array_pop = 最新一筆值
                value[last_yr_int] = combined_data[sorted_keys[-1]]
            else:
                # EPS/Profit: krsort 季度後取最近4季加總
                sorted_q_keys_desc = sorted(use_quarter_data.keys(), reverse=True)
                q_vals = [use_quarter_data[qk] for qk in sorted_q_keys_desc[:4]]
                value[last_yr_int] = sum(q_vals)

        return value

    bvps_yplq = _calc_year_plus_latest_q(combined_bv, use_latest_value_for_fallback=True)
    eps_yplq = _calc_year_plus_latest_q(combined_eps, use_latest_value_for_fallback=False)
    profit_yplq = _calc_year_plus_latest_q(combined_cont_ops, use_latest_value_for_fallback=False)

    # ---- PL_Parent_TTMGrowth — 舊版邏輯 (只算最新值) ----
    # sum = 最新 rolling 4Q (從最新 Q 往回推4季)
    # last_sum = 前一年 (latest_year - 1) 的 4 季加總
    # growth = (sum / last_sum - 1) × 100, 要求 both > 0
    pl_parent_ttm_growth_val = 0.0
    if len(q_ni_vals) >= 4 and q_periods:
        q_ni_dict: Dict[str, float] = {}
        for i, (qy, qs) in enumerate(q_periods):
            q_ni_dict[f"{qy}Q{qs}"] = q_ni_vals[i]
        # 找最新 Q
        sorted_keys_asc = sorted(q_ni_dict.keys())
        latest_q_key = sorted_keys_asc[-1]  # e.g. "2025Q4"
        late_year = int(latest_q_key[:4])
        late_q = int(latest_q_key[5:])
        # sum = rolling 4Q ending at latest Q
        ttm_sum = 0.0
        for j in range(4):
            t_year = late_year
            t_quarter = late_q - j
            if j != 0 and t_quarter <= 0:
                t_year -= 1
                t_quarter += 4
            ttm_sum += q_ni_dict.get(f"{t_year}Q{t_quarter}", 0.0)
        # last_sum = 前一年 4 季
        prev_year = late_year - 1
        last_sum = sum(q_ni_dict.get(f"{prev_year}Q{qi}", 0.0) for qi in range(1, 5))
        if last_sum > 0 and ttm_sum > 0:
            pl_parent_ttm_growth_val = (ttm_sum / last_sum - 1.0) * 100.0

    # ---- 選擇主要輸出 data ----
    primary_data = fq_data if period_type in ('FQ','CQ') else fy_data
    if period_count and len(primary_data) > period_count:
        primary_data = primary_data[-period_count:]

    # ---- 計算每筆 row ----
    for i, r in enumerate(primary_data):
        yr = _yr(r)
        qs = _qr(r)

        # OperatingEarning_TTM — 近4季 IQ_OPER_INC 加總
        if period_type in ('FQ','CQ') and yr is not None and qs is not None:
            # 找到這筆在 q_oi_vals 中的 index
            target = (yr, qs)
            q_idx = None
            for qi, qp in enumerate(q_periods):
                if qp == target:
                    q_idx = qi
            if q_idx is not None and q_idx >= 3:
                r['CUSTOM_OP_EARNING_TTM'] = str(sum(q_oi_vals[q_idx-3:q_idx+1]))
            elif q_idx is not None:
                r['CUSTOM_OP_EARNING_TTM'] = str(sum(q_oi_vals[:q_idx+1]))
            else:
                r['CUSTOM_OP_EARNING_TTM'] = '0.0'
        else:
            r['CUSTOM_OP_EARNING_TTM'] = str(_to_f(r.get('IQ_OPER_INC')))

        # InterestCoverageRatio_ForRating
        # PHP: if PBT > 0 && InterestExp == 0 → 100000; else use EBIT/InterestExp
        ebt = _to_f(r.get('IQ_EBT'))
        int_exp = _to_f(r.get('IQ_INTEREST_EXP'))
        ebit = _to_f(r.get('IQ_EBIT'))
        if ebt > 0 and abs(int_exp) < 1e-9:
            r['CUSTOM_ICR_RATING'] = '100000'
        elif abs(int_exp) >= 1e-9:
            r['CUSTOM_ICR_RATING'] = str(_safe_div(ebit, int_exp))
        else:
            r['CUSTOM_ICR_RATING'] = '0.0'

        # EBITDA_PerShare_OperatingIncome
        # PHP: EBITDA_OperatingIncome = OI + Depreciation + Amortization (3個帳號分開加)
        # source_accounts = [OI_Alt, AdjustmentsForDepreciationExpense, AdjustmentsForAmortisationExpense]
        # UA 對應: IQ_OPER_INC + IQ_DA_CF + IQ_ACCUM_AMORT_GW
        # PHP: value = EBITDA_OP / SharesOutstanding * 10
        # SharesOutstanding = (NI_Parent / EPS) * 10 → 淨效果 ×10 互消
        oi = _to_f(r.get('IQ_OPER_INC'))
        da_depr = _to_f(r.get('IQ_DA_CF'))        # AdjustmentsForDepreciationExpense
        da_amort = _to_f(r.get('IQ_ACCUM_AMORT_GW'))  # AdjustmentsForAmortisationExpense
        ebitda_op = oi + da_depr + da_amort
        ni_comp = _to_f(r.get('IQ_NI_COMPANY')) if r.get('IQ_NI_COMPANY') is not None else _to_f(r.get('IQ_NI_AVAIL_INCL'))
        eps_v = _to_f(r.get('IQ_BASIC_EPS_EXCL'))
        shares = _safe_div(ni_comp, eps_v) if abs(eps_v) >= 1e-6 else 0.0
        if abs(shares) > 1e-9:
            r['CUSTOM_EBITDA_OP_PS'] = str(ebitda_op / shares)
        else:
            r['CUSTOM_EBITDA_OP_PS'] = '0.0'

        # PayoutRatio_Adj_Ext_Quarterly (global latest valid)
        r['CUSTOM_PAYOUT_ADJ_Q'] = str(payout_adj_val)

        # PL_Parent_TTMGrowth (global latest value)
        r['CUSTOM_PL_PARENT_TTM_GR'] = str(pl_parent_ttm_growth_val)

        # OP_TTM_Growth_History — PHP version B (line 21061-21100)
        # PHP: 對每個 Q period，用 year-quarter 往回推算4季加總
        # 處理跨年 Q 遞減 (如 Q1 → 前一年 Q4, Q3, Q2)
        # $last_sum = 前一年的年度 OI; if both > 0 才計算
        if period_type in ('FQ','CQ') and yr is not None and qs is not None:
            try:
                qi_int = int(qs)
            except (ValueError, TypeError):
                qi_int = None
            if qi_int is not None:
                # 建立 period_key -> OI 的 lookup (含年度+季度)
                oi_lookup: Dict[str, float] = {}
                for idx_q, (qy, q_s) in enumerate(q_periods):
                    oi_lookup[f"{qy}Q{q_s}"] = q_oi_vals[idx_q]
                for y_k, y_v in yearly_oi.items():
                    oi_lookup[str(y_k)] = y_v
                # PHP: 往回推4季 (j=0..3), 處理跨年
                rolling_sum = 0.0
                for j in range(4):
                    t_year = yr
                    t_quarter = qi_int - j
                    if j != 0 and t_quarter <= 0:
                        t_year = yr - 1
                        t_quarter = t_quarter + 4  # PHP: case 0→Q4, -1→Q3, -2→Q2
                    t_period = f"{t_year}Q{t_quarter}"
                    rolling_sum += oi_lookup.get(t_period, 0.0)
                # last_sum = 前一年年度 OI
                prev_yr = yr - 1
                last_yr_annual = oi_lookup.get(str(prev_yr), 0.0)
                # PHP 21095: $last_sum > 0 && $sum > 0 才計算
                if last_yr_annual > 0 and rolling_sum > 0:
                    r['CUSTOM_OP_TTM_GR_HIST'] = str((rolling_sum / last_yr_annual - 1.0) * 100.0)
                else:
                    r['CUSTOM_OP_TTM_GR_HIST'] = None
            else:
                r['CUSTOM_OP_TTM_GR_HIST'] = None
        else:
            r['CUSTOM_OP_TTM_GR_HIST'] = None

        # BVPS_YearPlusLatestQ
        if yr is not None:
            r['CUSTOM_BVPS_YEAR_PLUS_LQ'] = str(bvps_yplq.get(yr, 0.0))
        else:
            r['CUSTOM_BVPS_YEAR_PLUS_LQ'] = None

        # EPS_YearPlusLatestQ
        if yr is not None:
            r['CUSTOM_EPS_YEAR_PLUS_LQ'] = str(eps_yplq.get(yr, 0.0))
        else:
            r['CUSTOM_EPS_YEAR_PLUS_LQ'] = None

        # ProfitCont_YearPlusLatestQ
        # 非台股無 ProfitLossFromContinuingOperations 數據，回傳 null
        if yr is not None:
            pv = profit_yplq.get(yr)
            r['CUSTOM_PROFIT_CONT_YR_LQ'] = str(pv) if pv is not None else None
        else:
            r['CUSTOM_PROFIT_CONT_YR_LQ'] = None

        # EV_To_EBITDA
        ev_ebitda = _compute_ev_to_ebitda_for_year(yr, r) if yr else None
        r['CUSTOM_EV_TO_EBITDA'] = str(ev_ebitda) if ev_ebitda is not None else None

        # BasicEarningsLossPerShare_TTM — 近4季 BasicEPS 加總
        # NormalizedBasicEPS_TTM — 近4季 NormalizedEPS 加總
        if period_type in ('FQ','CQ') and yr is not None and qs is not None:
            target = (yr, qs)
            q_idx_eps = None
            for qi_e, qp_e in enumerate(q_periods):
                if qp_e == target:
                    q_idx_eps = qi_e
            if q_idx_eps is not None and q_idx_eps >= 3:
                r['CUSTOM_BASIC_EPS_TTM'] = str(round(sum(q_eps_vals[q_idx_eps-3:q_idx_eps+1]), 4))
                r['CUSTOM_NORMALIZED_EPS_TTM'] = str(round(sum(q_norm_eps_vals[q_idx_eps-3:q_idx_eps+1]), 4))
            elif q_idx_eps is not None:
                r['CUSTOM_BASIC_EPS_TTM'] = str(round(sum(q_eps_vals[:q_idx_eps+1]), 4))
                r['CUSTOM_NORMALIZED_EPS_TTM'] = str(round(sum(q_norm_eps_vals[:q_idx_eps+1]), 4))
            else:
                r['CUSTOM_BASIC_EPS_TTM'] = '0.0'
                r['CUSTOM_NORMALIZED_EPS_TTM'] = '0.0'
        else:
            r['CUSTOM_BASIC_EPS_TTM'] = str(_to_f(r.get('IQ_BASIC_EPS_EXCL')))
            r['CUSTOM_NORMALIZED_EPS_TTM'] = str(_to_f(r.get('IQ_EPS_NORM')))

    # ---- 格式化輸出 ----
    out_data: List[Dict[str, Any]] = []
    for r in primary_data:
        out: Dict[str, Any] = {'identifier': r.get('Identifier', stock_code)}
        for sp_k, user_k in META_MAP:
            v = r.get(sp_k)
            if v is not None:
                out[user_k] = v
        for m in requested:
            sp = cfg.user_to_sp.get(m)
            if sp:
                out[m] = _clean(r.get(sp))
        out_data.append(out)

    return {
        'success': True,
        'message': f'extended_financial retrieved ({period_type}-{period_count})',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': out_data,
    }
# ═══════════════════════════════════════════════════════════════════════════════
# Public: 彙總計算 (應收/應付/長短期金融投資 — raw S&P passthrough)
# ═══════════════════════════════════════════════════════════════════════════════
async def get_aggregate_balance_sheet(stock_code: str, metrics: List[str], currency: str,
                                      period_type: str, period_count: int) -> Dict[str, Any]:
    """彙總 BS — 非台股直接取 S&P 單一 mnemonic，無需多帳戶加總"""
    return await _execute_report(stock_code, metrics, currency, period_type, period_count, 'aggregate_bs')


# ═══════════════════════════════════════════════════════════════════════════════
# Calculator: 進階財務比率延伸指標 (Advanced Ratios Extension)
# ═══════════════════════════════════════════════════════════════════════════════

def _calc_advanced_ext(data: List[Dict], **_):
    """進階財務比率延伸: 償債/結構/利潤 + 折舊/利潤率/成本率"""
    data.sort(key=lambda x: _parse_date(x.get(_JOIN_KEY, '')))

    for i, r in enumerate(data):
        rev = _to_f(r.get('IQ_TOTAL_REV'))
        op_inc = _to_f(r.get('IQ_OPER_INC'))
        ebt = _to_f(r.get('IQ_EBT'))
        ni_avail = _to_f(r.get('IQ_NI_AVAIL_INCL'))
        ni_c = _to_f(r.get('IQ_NI_COMPANY')) if r.get('IQ_NI_COMPANY') is not None else ni_avail
        gp = _to_f(r.get('IQ_GP'))
        ca, cl = _to_f(r.get('IQ_TOTAL_CA')), _to_f(r.get('IQ_TOTAL_CL'))
        tl, te = _to_f(r.get('IQ_TOTAL_LIAB')), _to_f(r.get('IQ_TOTAL_EQUITY'))
        lt_debt = _to_f(r.get('IQ_LT_DEBT'))
        sr, sub = _to_f(r.get('IQ_SR_BONDS_NOTES')), _to_f(r.get('IQ_SUB_BONDS_NOTES'))
        st_debt = _to_f(r.get('IQ_ST_DEBT'))
        cur_port_debt = _to_f(r.get('IQ_CURRENT_PORT_DEBT'))
        debt_issued = _to_f(r.get('IQ_TOTAL_DEBT_ISSUED'))
        debt_repaid = _to_f(r.get('IQ_TOTAL_DEBT_REPAID'))
        da_cf = _to_f(r.get('IQ_DA_CF'))
        cogs = _to_f(r.get('IQ_COST_REV'))

        # ── 償債 / 財務結構 ──
        lt_fin_debts = lt_debt + sr + sub + cur_port_debt
        r['CUSTOM_LT_FIN_DEBTS'] = str(lt_fin_debts)
        r['CUSTOM_FIN_DEBT_BURDEN'] = str(lt_fin_debts + st_debt)
        r['CUSTOM_LT_DEBT_INC_DEC'] = str(debt_issued + debt_repaid)
        total_cap = lt_debt + sr + sub + te
        r['CUSTOM_TOTAL_CAPITAL'] = str(total_cap)
        r['CUSTOM_RETURN_ON_TOTAL_CAP'] = str(_to_f(r.get('IQ_RETURN_CAPITAL')))

        # ── 利潤補充 ──
        r['CUSTOM_PL_PARENT_COMBINED'] = str(ni_c)
        r['CUSTOM_OPER_PROFIT_ALT'] = str(op_inc)
        r['CUSTOM_GP_OPERATIONS'] = str(gp)

        shares_out = _to_f(r.get('IQ_SHARESOUTSTANDING'))
        r['CUSTOM_NCAV_GRAHAM'] = str(_safe_div(ca - tl, shares_out)) if shares_out > 0 else '0.0'

        # CurrentRatio_YoY_ppt
        cur_ratio_val = _safe_div(ca * 100, cl)
        prev_cr = 0.0
        if i > 0:
            y_raw = r.get('IQ_FY') or r.get('IQ_CAL_Y')
            q_raw = r.get('IQ_FQ') or r.get('IQ_CAL_Q')
            if y_raw is not None and q_raw is not None:
                try:
                    c_y = int(str(y_raw).replace('Q', '').strip())
                    c_q = str(q_raw).replace('Q', '').strip()
                    for pr in data[:i]:
                        py = pr.get('IQ_FY') or pr.get('IQ_CAL_Y')
                        pq = pr.get('IQ_FQ') or pr.get('IQ_CAL_Q')
                        if py and pq and int(str(py).replace('Q', '').strip()) == c_y - 1 and str(pq).replace('Q', '').strip() == c_q:
                            prev_cr = _safe_div(_to_f(pr.get('IQ_TOTAL_CA')) * 100, _to_f(pr.get('IQ_TOTAL_CL')))
                            break
                except Exception:
                    pass
        r['CUSTOM_CURRENT_RATIO_YOY_PPT'] = str(cur_ratio_val - prev_cr) if cur_ratio_val > 0 and prev_cr > 0 else '0.0'

        # ── 折舊 / 利潤率 / 成本率 ──
        r['CUSTOM_DEPR_TO_GP'] = str(_safe_div(da_cf * 100, gp)) if da_cf > 0 else '0.0'
        r['CUSTOM_DEPR_TO_REV'] = str(_safe_div(da_cf * 100, rev)) if da_cf > 0 else '0.0'
        ebitda_op = op_inc + da_cf
        r['CUSTOM_EBITDA_OP_MARGIN'] = str(_safe_div(ebitda_op * 100, rev)) if ebitda_op > 0 else '0.0'
        non_oper = ebt - op_inc
        r['CUSTOM_NON_OPER_TO_REV'] = str(_safe_div(non_oper * 100, rev)) if non_oper > 0 else '0.0'
        r['CUSTOM_OPER_COST_RATIO'] = str(_safe_div(cogs * 100, rev)) if cogs > 0 else '0.0'


# ── 取得 IQ_SHARESOUTSTANDING (market API, 非 financials API) ──
async def _fetch_shares_outstanding(ident: str, currency: str, start: str, end: str) -> Dict[str, float]:
    """Fetch IQ_SHARESOUTSTANDING via get_market_info_time_series"""
    raw = await _ext_client.request('get_market_info_time_series', {
        'identifiers': [ident],
        'properties': {
            'startDate': start, 'endDate': end,
            'currencyId': currency, 'frequency': 'Yearly',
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
            dt = _parse_date(ds)
            if dt.year > 1:
                result[str(dt.year)] = _to_f(_clean(so))
    return result


# ═══════════════════════════════════════════════════════════════════════════════
# Public: 進階財務比率延伸
# ═══════════════════════════════════════════════════════════════════════════════
async def get_advanced_ext(
    stock_code: str,
    metrics: List[str],
    currency: str,
    period_type: str,
    period_count: int,
) -> Dict[str, Any]:
    """取得進階財務比率延伸指標 (償債/結構/利潤 + 折舊/利潤率/成本率)"""
    start_time = time.perf_counter()
    _validate_currency(currency)

    cfg = REPORT_REGISTRY['advanced_ext']
    requested = list(dict.fromkeys(metrics))
    invalid = set(requested) - cfg.allowed
    if invalid:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, detail=f'Invalid metrics: {invalid}')

    # 組裝 S&P mnemonics
    needs_pricing = PRICING_METRIC in set(requested)
    api_mnemonics: Set[str] = set()
    needs_custom = False
    for m in requested:
        if m == PRICING_METRIC:
            continue
        sp = cfg.user_to_sp.get(m)
        if sp and sp in cfg.raw_sp:
            api_mnemonics.add(sp)
        else:
            needs_custom = True
    if needs_custom or cfg.has_custom:
        api_mnemonics |= cfg.deps
    api_mnemonics |= META_API_KEYS

    pt_str = f'IQ_{period_type}-{period_count}'

    # Fetch 財報 + 股數 (並行)
    try:
        now = datetime.now()
        so_start = now.replace(year=now.year - (period_count + 2)).strftime('%m/%d/%Y')
        so_end = now.strftime('%m/%d/%Y')

        tasks = [_fetch_chunked(stock_code, api_mnemonics, currency, pt_str)]
        if needs_pricing:
            lb = period_count + 1 if period_type == 'FY' else (period_count // 4) + 2
            ps = now.replace(year=now.year - lb).strftime('%m/%d/%Y')
            tasks.append(_fetch_pricing(stock_code, currency, ps, so_end))
        tasks.append(_fetch_shares_outstanding(stock_code, currency, so_start, so_end))

        results = await asyncio.gather(*tasks)
        raw_data = results[0]
        price_map = results[1] if needs_pricing else {}
        shares_map = results[-1]
    except HTTPException:
        raise
    except Exception as e:
        await _ext_logger.log_and_raise(e, error_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    if not raw_data:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail='No data found')

    # Merge shares_outstanding 到每筆 row
    for r in raw_data:
        pd_str = r.get(_JOIN_KEY, '')
        dt = _parse_date(pd_str)
        yr = str(dt.year) if dt.year > 1 else None
        if yr:
            so_val = shares_map.get(yr) or shares_map.get(str(int(yr) - 1))
            if so_val:
                r['IQ_SHARESOUTSTANDING'] = so_val

    # 計算
    _calc_advanced_ext(raw_data, period_type=period_type)

    # 組裝回傳
    data: List[Dict[str, Any]] = []
    for row in raw_data:
        out: Dict[str, Any] = {'identifier': row.get('Identifier', stock_code)}
        for sp_k, user_k in META_MAP:
            v = row.get(sp_k)
            if v is not None:
                out[user_k] = v
        for m in requested:
            if m == PRICING_METRIC:
                out[m] = _match_price(row.get(_JOIN_KEY, ''), price_map)
            else:
                sp = cfg.user_to_sp.get(m, m)
                out[m] = _clean(row.get(sp))
        data.append(out)

    return {
        'success': True,
        'message': f'advanced_ext retrieved ({period_type}-{period_count})',
        'elapsed_seconds': round(time.perf_counter() - start_time, 3),
        'data': data,
    }
