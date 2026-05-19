from __future__ import annotations
from fastapi import HTTPException,status
from typing import List,Set,Dict,Any
from datetime import datetime,timedelta
from dateutil.relativedelta import relativedelta
import time,asyncio

from app.utils.error_logger import ErrorLogger
from app.adapters.spgmi_client import SPGMIClient
from app.api.services.sp_financials_config import (
    META_MAP,META_API_KEYS,PRICING_METRIC,
    REPORT_REGISTRY,ReportConfig,
    MARKET_PRICING_SET,MARKET_INFO_SET,MARKET_USER_TO_SP,
    MARKET_ALLOWED,VALUATION_ALLOWED,DIVIDEND_ALLOWED,
    SUPPORTED_CURRENCIES,
)

_logger = ErrorLogger(service_name='sp_financials')
_client = SPGMIClient()

_MAX_PER_REQ = 10
_JOIN_KEY = 'IQ_PERIODDATE'
_INVALID_TOKENS = ('Data Unavailable','Not Entitled','Invalid Identifier')

# Shared Helpers
def _to_f(v: Any)->float:
    if v is None: return 0.0
    try: return float(v)
    except (ValueError,TypeError): return 0.0

def _safe_div(n: float,d: float,default: float=0.0)->float:
    return (n/d) if d else default

def _parse_date(d: Any)->datetime:
    if not d: return datetime.min
    try: return datetime.strptime(str(d).split(' ')[0],'%m/%d/%Y')
    except Exception:
        try: return datetime.strptime(str(d).split('T')[0],'%Y-%m-%d')
        except Exception: return datetime.min

def _clean(v: Any)->Any:
    if isinstance(v,str):
        for t in _INVALID_TOKENS:
            if t in v: return None
    return v

def _validate_currency(currency: str):
    if currency not in SUPPORTED_CURRENCIES:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,detail=f'Unsupported currency: {currency}')

# Core API
async def _fetch_api(ident: str,mnemonics: Set[str],currency: str,pt: str)->List[Dict[str,Any]]:
    raw = await _client.request('get_financials_historical',{
        'identifiers': [ident],'mnemonics': list(mnemonics),
        'properties': {'currencyId': currency,'currencyConversionModeId': 'HISTORICAL','periodType': pt},
    })
    if not raw: return []
    return [{k: _clean(v) for k,v in row.items()} for row in raw]

async def _fetch_chunked(ident: str,mnemonics: Set[str],currency: str,pt: str)->List[Dict[str,Any]]:
    ml = list(mnemonics - {_JOIN_KEY})
    if (len(ml)+1) <= _MAX_PER_REQ:
        return await _fetch_api(ident,mnemonics | {_JOIN_KEY},currency,pt)
    cs = _MAX_PER_REQ - 1
    chunks = [ml[i:i+cs] for i in range(0,len(ml),cs)]
    results = await asyncio.gather(*[_fetch_api(ident,set(c)|{_JOIN_KEY},currency,pt) for c in chunks])
    merged: Dict[str,Dict[str,Any]] = {}
    for rows in results:
        for row in rows:
            pk = row.get(_JOIN_KEY)
            if not pk: continue
            merged.setdefault(pk,{}).update(row)
    return list(merged.values())

async def _fetch_pricing(ident: str,currency: str,start: str,end: str)->Dict[str,str]:
    raw = await _client.request('get_pricing_info_time_series',{
        'identifiers': [ident],
        'properties': {'startDate': start,'endDate': end,'currencyId': currency,'frequency': 'Daily','currencyConversionModeId': 'HISTORICAL'},
    })
    if not raw: return {}
    rows = raw if isinstance(raw,list) else raw.get('data',[]) if isinstance(raw,dict) else []
    pm: Dict[str,str] = {}
    for row in rows:
        ds = row.get('date') or row.get('pricingDate') or row.get('asOfDate')
        cl = row.get('IQ_CLOSEPRICE')
        if ds and cl is not None:
            dt = _parse_date(ds)
            if dt.year > 1: pm[dt.strftime('%Y-%m-%d')] = _clean(str(cl))
    return pm

def _match_price(pd_str: str,pm: Dict[str,str])->Any:
    dt = _parse_date(pd_str)
    if dt.year <= 1 or not pm: return None
    key = dt.strftime('%Y-%m-%d')
    if key in pm: return pm[key]
    for off in range(1,11):
        key = (dt - timedelta(days=off)).strftime('%Y-%m-%d')
        if key in pm: return pm[key]
    return None

# Calculators (in-place, S&P key space)
def _calc_income_statement(data: List[Dict],**_):
    for r in data:
        gp,op = _to_f(r.get('IQ_GP')),_to_f(r.get('IQ_OPER_INC'))
        sga,sm = _to_f(r.get('IQ_SGA_SUPPL')),_to_f(r.get('IQ_SALES_MARKETING'))
        ebt = _to_f(r.get('IQ_EBT'))
        r['CUSTOM_OPER_EXP'] = str(gp-op)
        r['CUSTOM_ADMIN_EXP'] = str(sga-sm)
        r['CUSTOM_NON_OPER_INC_EXP'] = str(ebt-op)

def _calc_balance_sheet(data: List[Dict],**_):
    for r in data:
        ta,ca = _to_f(r.get('IQ_TOTAL_ASSETS')),_to_f(r.get('IQ_TOTAL_CA'))
        tl,cl = _to_f(r.get('IQ_TOTAL_LIAB')),_to_f(r.get('IQ_TOTAL_CL'))
        sr,sub = _to_f(r.get('IQ_SR_BONDS_NOTES')),_to_f(r.get('IQ_SUB_BONDS_NOTES'))
        r['CUSTOM_NON_CURRENT_ASSETS'] = str(ta-ca)
        r['CUSTOM_NON_CURRENT_LIAB'] = str(tl-cl)
        r['CUSTOM_BONDS_PAYABLE'] = str(sr+sub)

def _calc_cash_flow(data: List[Dict],**_):
    for r in data:
        r['CUSTOM_FREE_CASH_FLOW'] = str(_to_f(r.get('IQ_CASH_OPER'))+_to_f(r.get('IQ_CASH_INVEST')))

def _calc_per_share(data: List[Dict],**_):
    for r in data:
        ni = r.get('IQ_NI_COMPANY') if r.get('IQ_NI_COMPANY') is not None else r.get('IQ_NI_AVAIL_INCL')
        ni_v,eps_v = _to_f(ni),_to_f(r.get('IQ_BASIC_EPS_EXCL'))
        shares = _safe_div(ni_v*10,eps_v)
        ocf = _to_f(r.get('IQ_CASH_OPER'))
        fcf = ocf + _to_f(r.get('IQ_CASH_INVEST'))
        r['CUSTOM_OCF_PER_SHARE'] = str(_safe_div(ocf,shares) if shares > 0 else 0.0)
        r['CUSTOM_FCF_PER_SHARE'] = str(_safe_div(fcf,shares) if shares > 0 else 0.0)

def _calc_advanced_ratios(data: List[Dict],**_):
    data.sort(key=lambda x: _parse_date(x.get(_JOIN_KEY,'')))
    for i,r in enumerate(data):
        rev = _to_f(r.get('IQ_TOTAL_REV'))
        op_inc = _to_f(r.get('IQ_OPER_INC'))
        ebt = _to_f(r.get('IQ_EBT'))
        ni_avail = _to_f(r.get('IQ_NI_AVAIL_INCL'))
        ni_comp = _to_f(r.get('IQ_NI_COMPANY')) if r.get('IQ_NI_COMPANY') is not None else ni_avail
        gp,sga,sm = _to_f(r.get('IQ_GP')),_to_f(r.get('IQ_SGA_SUPPL')),_to_f(r.get('IQ_SALES_MARKETING'))
        rd,ebit = _to_f(r.get('IQ_RD_EXP')),_to_f(r.get('IQ_EBIT'))
        int_exp = _to_f(r.get('IQ_INTEREST_EXP'))
        ca,cl = _to_f(r.get('IQ_TOTAL_CA')),_to_f(r.get('IQ_TOTAL_CL'))
        inv,ocf = _to_f(r.get('IQ_INVENTORY')),_to_f(r.get('IQ_CASH_OPER'))
        ta,tl,te = _to_f(r.get('IQ_TOTAL_ASSETS')),_to_f(r.get('IQ_TOTAL_LIAB')),_to_f(r.get('IQ_TOTAL_EQUITY'))
        lt_debt = _to_f(r.get('IQ_LT_DEBT'))
        sr,sub = _to_f(r.get('IQ_SR_BONDS_NOTES')),_to_f(r.get('IQ_SUB_BONDS_NOTES'))
        gppe,re,apic = _to_f(r.get('IQ_GPPE')),_to_f(r.get('IQ_RE')),_to_f(r.get('IQ_APIC'))

        prev_te = _to_f(data[i-1].get('IQ_TOTAL_EQUITY')) if i > 0 else te
        prev_ta = _to_f(data[i-1].get('IQ_TOTAL_ASSETS')) if i > 0 else ta
        avg_te,avg_ta = (te+prev_te)*0.5,(ta+prev_ta)*0.5

        r['CUSTOM_OP_MARGIN'] = str(_safe_div(op_inc*100,rev))
        r['CUSTOM_EBT_MARGIN'] = str(_safe_div(ebt*100,rev))
        r['CUSTOM_NI_MARGIN'] = str(_safe_div(ni_avail*100,rev))
        r['CUSTOM_NI_COMPANY_MARGIN'] = str(_safe_div(ni_comp*100,rev))
        r['CUSTOM_OP_WEIGHT'] = str(_safe_div(op_inc*100,ebt))
        r['CUSTOM_OPER_EXP_RATIO'] = str(_safe_div((gp-op_inc)*100,rev))
        r['CUSTOM_SALES_MARKETING_RATIO'] = str(_safe_div(sm*100,rev))
        r['CUSTOM_ADMIN_EXP_RATIO'] = str(_safe_div((sga-sm)*100,rev))
        r['CUSTOM_RD_EXP_RATIO'] = str(_safe_div(rd*100,rev))
        r['CUSTOM_ROE_COMPANY'] = str(_safe_div(ni_comp*100,avg_te))
        r['CUSTOM_ROA_COMPANY'] = str(_safe_div(ni_comp*100,avg_ta))
        r['CUSTOM_INTEREST_COVERAGE'] = str(_safe_div(ebit,int_exp))
        r['CUSTOM_CURRENT_RATIO'] = str(_safe_div(ca*100,cl))
        r['CUSTOM_QUICK_RATIO'] = str(_safe_div((ca-inv)*100,cl))
        r['CUSTOM_OCF_RATIO'] = str(_safe_div(ocf*100,cl))
        r['CUSTOM_DEBT_RATIO'] = str(_safe_div(tl*100,ta))
        r['CUSTOM_DEBT_EQUITY_RATIO'] = str(_safe_div(tl*100,te))
        r['CUSTOM_EQUITY_DEBT_RATIO'] = str(_safe_div(te*100,tl))
        r['CUSTOM_LEVERAGE_RATIO'] = str(_safe_div(ta,te))
        lt_cap = lt_debt+sr+sub+te
        r['CUSTOM_LT_CAP_TO_GPPE'] = str(_safe_div(lt_cap*100,gppe))
        r['CUSTOM_EQUITY_RATIO'] = str(_safe_div(te*100,ta))
        r['CUSTOM_RE_TO_EQUITY'] = str(_safe_div(re*100,te))
        r['CUSTOM_APIC_TO_EQUITY'] = str(_safe_div(apic*100,te))

def _calc_efficiency(data: List[Dict],**kwargs):
    data.sort(key=lambda x: _parse_date(x.get(_JOIN_KEY,'')))
    period_type = kwargs.get('period_type','FY')
    days = 365 if period_type == 'FY' else 90
    for i,r in enumerate(data):
        rev,cogs = _to_f(r.get('IQ_TOTAL_REV')),_to_f(r.get('IQ_COST_REV'))
        ta,gppe = _to_f(r.get('IQ_TOTAL_ASSETS')),_to_f(r.get('IQ_GPPE'))
        wc = _to_f(r.get('IQ_TOTAL_CA'))-_to_f(r.get('IQ_TOTAL_CL'))
        inv,ar,ap = _to_f(r.get('IQ_INVENTORY')),_to_f(r.get('IQ_TOTAL_RECEIV')),_to_f(r.get('IQ_AP'))
        prev = data[i-1] if i > 0 else r
        avg_ta = (ta+_to_f(prev.get('IQ_TOTAL_ASSETS')))*0.5
        avg_gppe = (gppe+_to_f(prev.get('IQ_GPPE')))*0.5
        avg_wc = (wc+(_to_f(prev.get('IQ_TOTAL_CA'))-_to_f(prev.get('IQ_TOTAL_CL'))))*0.5
        avg_inv = (inv+_to_f(prev.get('IQ_INVENTORY')))*0.5
        avg_ar = (ar+_to_f(prev.get('IQ_TOTAL_RECEIV')))*0.5
        avg_ap = (ap+_to_f(prev.get('IQ_AP')))*0.5
        at = _safe_div(rev,avg_ta); fat = _safe_div(rev,avg_gppe)
        wct = _safe_div(rev,avg_wc); it = _safe_div(cogs,avg_inv)
        rt = _safe_div(rev,avg_ar); pt = _safe_div(cogs,avg_ap)
        rd = _safe_div(days,rt); id_ = _safe_div(days,it); pd_ = _safe_div(days,pt)
        r['CUSTOM_ASSET_TURNOVER'] = str(at)
        r['CUSTOM_FIXED_ASSET_TURNOVER'] = str(fat)
        r['CUSTOM_WORKING_CAPITAL_TURNOVER'] = str(wct)
        r['CUSTOM_INVENTORY_TURNOVER'] = str(it)
        r['CUSTOM_RECEIVABLES_TURNOVER'] = str(rt)
        r['CUSTOM_PAYABLES_TURNOVER'] = str(pt)
        r['CUSTOM_RECEIVABLES_DAYS'] = str(rd)
        r['CUSTOM_INVENTORY_DAYS'] = str(id_)
        r['CUSTOM_PAYABLES_DAYS'] = str(pd_)
        r['CUSTOM_CCC'] = str((rd+id_)-pd_)

def _calc_growth(data: List[Dict],**_):
    data.sort(key=lambda x: _parse_date(x.get(_JOIN_KEY,'')))
    # YoY 基礎
    for i,r in enumerate(data):
        y_raw = r.get('IQ_FY') or r.get('IQ_CAL_Y')
        q_raw = r.get('IQ_FQ') or r.get('IQ_CAL_Q')
        prev_row = None
        if y_raw is not None and q_raw is not None:
            try:
                c_y = int(str(y_raw).replace('Q','').strip())
                c_q = str(q_raw).replace('Q','').strip()
                for pr in data[:i]:
                    py = pr.get('IQ_FY') or pr.get('IQ_CAL_Y')
                    pq = pr.get('IQ_FQ') or pr.get('IQ_CAL_Q')
                    if py and pq and int(str(py).replace('Q','').strip()) == c_y-1 and str(pq).replace('Q','').strip() == c_q:
                        prev_row = pr; break
            except Exception: pass
        c_rev,c_op,c_ni = _to_f(r.get('IQ_TOTAL_REV')),_to_f(r.get('IQ_OPER_INC')),_to_f(r.get('IQ_NI_AVAIL_INCL'))
        p_rev = _to_f(prev_row.get('IQ_TOTAL_REV')) if prev_row else 0.0
        p_op = _to_f(prev_row.get('IQ_OPER_INC')) if prev_row else 0.0
        p_ni = _to_f(prev_row.get('IQ_NI_AVAIL_INCL')) if prev_row else 0.0
        r['CUSTOM_REV_YOY'] = str(_safe_div((c_rev-p_rev)*100,p_rev)) if prev_row else '0.0'
        r['CUSTOM_OP_INC_YOY'] = str(_safe_div((c_op-p_op)*100,p_op)) if prev_row else '0.0'
        r['CUSTOM_NI_YOY'] = str(_safe_div((c_ni-p_ni)*100,p_ni)) if prev_row else '0.0'

    # 月度展開
    mm: Dict[str,float] = {}
    for r in data:
        y_raw = r.get('IQ_FY') or r.get('IQ_CAL_Y')
        q_raw = r.get('IQ_FQ') or r.get('IQ_CAL_Q')
        if y_raw is not None and q_raw is not None:
            try:
                ys = str(int(str(y_raw).replace('Q','').strip()))
                qs = str(q_raw).replace('Q','').strip()
                v = _to_f(r.get('IQ_TOTAL_REV'))/3.0
                for m in {'1':['01','02','03'],'2':['04','05','06'],'3':['07','08','09'],'4':['10','11','12']}.get(qs,[]):
                    mm[f'{ys}{m}'] = v
            except Exception: pass

    def _12m_sum(end_s):
        total = 0.0
        try:
            edt = datetime.strptime(end_s,'%Y%m')
            for off in range(12): total += mm.get((edt-relativedelta(months=off)).strftime('%Y%m'),0.0)
        except Exception: pass
        return total

    for r in data:
        y_raw = r.get('IQ_FY') or r.get('IQ_CAL_Y')
        q_raw = r.get('IQ_FQ') or r.get('IQ_CAL_Q')
        if y_raw is not None and q_raw is not None:
            try:
                yi = int(str(y_raw).replace('Q','').strip())
                qs = str(q_raw).replace('Q','').strip()
                cm = f"{yi}{'03' if qs=='1' else '06' if qs=='2' else '09' if qs=='3' else '12'}"
                cv = mm.get(cm,0.0)
                p3 = (datetime.strptime(cm,'%Y%m')-relativedelta(months=3)).strftime('%Y%m')
                p1y = (datetime.strptime(cm,'%Y%m')-relativedelta(years=1)).strftime('%Y%m')
                r['CUSTOM_REV_MOM'] = str(_safe_div((cv-mm.get(p3,0.0))*100,mm.get(p3,0.0)))
                r['CUSTOM_REV_YOY_MONTHLY'] = str(_safe_div((cv-mm.get(p1y,0.0))*100,mm.get(p1y,0.0)))
                cy,py = _12m_sum(cm),_12m_sum(p1y)
                r['CUSTOM_REV_YTD_YOY'] = str(_safe_div((cy-py)*100,py))
            except Exception:
                r['CUSTOM_REV_MOM'] = '0.0'
                r['CUSTOM_REV_YOY_MONTHLY'] = '0.0'
                r['CUSTOM_REV_YTD_YOY'] = '0.0'
        else:
            r['CUSTOM_REV_MOM'] = '0.0'
            r['CUSTOM_REV_YOY_MONTHLY'] = '0.0'
            r['CUSTOM_REV_YTD_YOY'] = '0.0'

# Calculator 註冊表
_CALCULATORS: Dict[str,Any] = {
    'income_statement': _calc_income_statement,
    'balance_sheet': _calc_balance_sheet,
    'cash_flow': _calc_cash_flow,
    'per_share': _calc_per_share,
    'advanced_ratios': _calc_advanced_ratios,
    'efficiency': _calc_efficiency,
    'growth': _calc_growth
}

# Generic Pipeline
async def _execute_report(stock_code: str,metrics: List[str],currency: str,period_type: str,period_count: int,report_type: str)->Dict[str,Any]:
    start_time = time.perf_counter()
    _validate_currency(currency)

    cfg: ReportConfig = REPORT_REGISTRY[report_type]

    # 驗證
    requested = list(dict.fromkeys(metrics))
    requested_set = set(requested)
    invalid = requested_set - cfg.allowed
    if invalid:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,detail=f'Invalid metrics: {invalid}')

    # 組裝 S&P mnemonics
    needs_pricing = PRICING_METRIC in requested_set
    api_mnemonics: Set[str] = set()
    needs_custom = False
    for m in requested:
        if m == PRICING_METRIC: continue
        sp = cfg.user_to_sp.get(m)
        if sp and sp in cfg.raw_sp:
            api_mnemonics.add(sp)
        elif sp:
            needs_custom = True
        else:
            needs_custom = True
    if needs_custom or cfg.has_custom:
        api_mnemonics |= cfg.deps
    api_mnemonics |= META_API_KEYS

    pt_str = f'IQ_{period_type}-{period_count}'

    # Fetch (並行 pricing 如需)
    try:
        if needs_pricing:
            now = datetime.now()
            lb = period_count+1 if period_type == 'FY' else (period_count//4)+2
            ps = now.replace(year=now.year-lb).strftime('%m/%d/%Y')
            pe = now.strftime('%m/%d/%Y')
            raw_data,price_map = await asyncio.gather(
                _fetch_chunked(stock_code,api_mnemonics,currency,pt_str),
                _fetch_pricing(stock_code,currency,ps,pe),
            )
        else:
            raw_data = await _fetch_chunked(stock_code,api_mnemonics,currency,pt_str)
            price_map = {}
    except HTTPException: raise
    except Exception as e: await _logger.log_and_raise(e,error_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    if not raw_data:
        raise HTTPException(status.HTTP_404_NOT_FOUND,detail='No data found')

    # 計算
    calc = _CALCULATORS.get(report_type)
    if calc:
        calc(raw_data,period_type=period_type)

    # 組裝回傳 (有序)
    data: List[Dict[str,Any]] = []
    for row in raw_data:
        out: Dict[str,Any] = {'identifier': row.get('Identifier',stock_code)}
        for sp_k,user_k in META_MAP:
            v = row.get(sp_k)
            if v is not None: out[user_k] = v
        for m in requested:
            if m == PRICING_METRIC:
                out[m] = _match_price(row.get(_JOIN_KEY,''),price_map)
            else:
                sp = cfg.user_to_sp.get(m,m)
                out[m] = _clean(row.get(sp))
        data.append(out)

    return {
        'success': True,
        'message': f'{report_type} retrieved ({period_type}-{period_count})',
        'elapsed_seconds': round(time.perf_counter()-start_time,3),
        'data': data,
    }

# Public: 標準報表
async def get_income_statement(sc,m,c,pt,pc): return await _execute_report(sc,m,c,pt,pc,'income_statement')
async def get_balance_sheet(sc,m,c,pt,pc): return await _execute_report(sc,m,c,pt,pc,'balance_sheet')
async def get_cash_flow(sc,m,c,pt,pc): return await _execute_report(sc,m,c,pt,pc,'cash_flow')
async def get_ratios(sc,m,c,pt,pc): return await _execute_report(sc,m,c,pt,pc,'ratios')
async def get_calculate(sc,m,c,pt,pc): return await _execute_report(sc,m,c,pt,pc,'calculate')
async def get_per_share(sc,m,c,pt,pc): return await _execute_report(sc,m,c,pt,pc,'per_share')
async def get_advanced_ratios(sc,m,c,pt,pc): return await _execute_report(sc,m,c,pt,pc,'advanced_ratios')
async def get_efficiency(sc,m,c,pt,pc): return await _execute_report(sc,m,c,pt,pc,'efficiency')
async def get_growth(sc,m,c,pt,pc): return await _execute_report(sc,m,c,pt,pc,'growth')

# Public: 市場資料
async def get_market(stock_code: str,metrics: List[str],currency: str,start_date: str,end_date: str)->Dict[str,Any]:
    start_time = time.perf_counter()
    _validate_currency(currency)

    requested = list(dict.fromkeys(metrics))
    requested_set = set(requested)
    invalid = requested_set - MARKET_ALLOWED
    if invalid: raise HTTPException(status.HTTP_400_BAD_REQUEST,detail=f'Invalid metrics: {invalid}')

    sp_pricing = [MARKET_USER_TO_SP[m] for m in requested if MARKET_USER_TO_SP[m] in MARKET_PRICING_SET]
    sp_info = [MARKET_USER_TO_SP[m] for m in requested if MARKET_USER_TO_SP[m] in MARKET_INFO_SET]

    props = {'startDate': start_date,'endDate': end_date,'currencyId': currency,'frequency': 'Daily','currencyConversionModeId': 'HISTORICAL'}
    tasks = []
    if sp_pricing: tasks.append(_client.request('get_pricing_info_time_series',{'identifiers': [stock_code],'properties': props}))
    if sp_info: tasks.append(_client.request('get_market_info_time_series',{'identifiers': [stock_code],'properties': props}))

    try:
        results = await asyncio.gather(*tasks)
    except Exception as e: await _logger.log_and_raise(e,error_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    raw = []
    for res in results:
        if isinstance(res,list): raw.extend(res)
        elif isinstance(res,dict) and 'data' in res: raw.extend(res['data'])

    date_keys = ('date','pricingDate','asOfDate')
    data: List[Dict[str,Any]] = []
    for row in raw:
        out: Dict[str,Any] = {}
        out['identifier'] = row.get('Identifier',stock_code)
        for dk in date_keys:
            if dk in row: out['date'] = row[dk]; break
        has_metric = False
        for m in requested:
            sp = MARKET_USER_TO_SP[m]
            v = _clean(row.get(sp))
            if v is not None: has_metric = True
            out[m] = v
        if has_metric: data.append(out)

    return {
        'success': True,
        'message': f'Market data retrieved from {start_date} to {end_date}',
        'elapsed_seconds': round(time.perf_counter()-start_time,3),
        'data': data,
    }

# Public: 估值
async def get_valuation(stock_code: str,metrics: List[str],currency: str,start_date: str,end_date: str)->Dict[str,Any]:
    start_time = time.perf_counter()
    _validate_currency(currency)

    requested = list(dict.fromkeys(metrics))
    invalid = set(requested) - VALUATION_ALLOWED
    if invalid: raise HTTPException(status.HTTP_400_BAD_REQUEST,detail=f'Invalid metrics: {invalid}')

    mkt_props = {'startDate': start_date,'endDate': end_date,'currencyId': currency,'frequency': 'Daily','currencyConversionModeId': 'HISTORICAL'}
    pricing_t = _client.request('get_pricing_info_time_series',{'identifiers': [stock_code],'properties': mkt_props})
    info_t = _client.request('get_market_info_time_series', {'identifiers': [stock_code],'properties': mkt_props})
    fin_t = _fetch_api(stock_code,{'IQ_EPS_NORM','IQ_BV_SHARE','IQ_CAL_Y','IQ_CAL_Q',_JOIN_KEY},currency,'IQ_FQ-39')

    results = await asyncio.gather(pricing_t,info_t,fin_t,return_exceptions=True)

    # 日市場資料
    mkt_raw = []
    for res in results[:2]:
        if isinstance(res,list): mkt_raw.extend(res)
        elif isinstance(res,dict) and 'data' in res: mkt_raw.extend(res['data'])

    daily: Dict[str,Dict] = {}
    for row in mkt_raw:
        ds = row.get('date') or row.get('pricingDate') or row.get('asOfDate')
        dt = _parse_date(ds)
        if dt.year == 1: continue
        dk = dt.strftime('%Y-%m-%d')
        daily.setdefault(dk,{'_dt': dt}).update(row)

    # 月底取樣
    monthly: Dict[str,Dict] = {}
    for dk,row in daily.items():
        dt = row['_dt']
        ym = dt.strftime('%Y-%m')
        if ym not in monthly or dt > monthly[ym]['_dt']:
            monthly[ym] = row; monthly[ym]['date'] = dk

    # 季財報 → TTM EPS
    fin_dict: Dict[tuple,Dict] = {}
    fin_res = results[2]
    if isinstance(fin_res,list):
        fin_res.sort(key=lambda x: _parse_date(x.get(_JOIN_KEY,'')))
        for i,r in enumerate(fin_res):
            y = r.get('IQ_CAL_Y'); q = r.get('IQ_CAL_Q')
            if y is None or q is None: continue
            try:
                yi = int(str(y).replace('Q','').strip())
                qi = int(str(q).replace('Q','').strip())
            except Exception: continue
            ttm = _to_f(r.get('IQ_EPS_NORM'))
            if i >= 3: ttm += sum(_to_f(fin_res[i-j].get('IQ_EPS_NORM')) for j in range(1,4))
            fin_dict[(yi,qi)] = {'eps_ttm': ttm,'bv': _to_f(r.get('IQ_BV_SHARE'))}

    # 合併
    data: List[Dict[str,Any]] = []
    for ym in sorted(monthly.keys()):
        mr = monthly[ym]; dt = mr['_dt']
        q = (dt.month-1)//3+1
        fi = fin_dict.get((dt.year,q),{})
        adj = _to_f(mr.get('IQ_CLOSEPRICE_ADJ'))
        eps_ttm = fi.get('eps_ttm',0.0); bv = fi.get('bv',0.0)
        pe = str(adj/eps_ttm) if abs(eps_ttm) >= 1e-6 else None
        pb = str(adj/bv) if abs(bv) >= 1e-6 else None

        out: Dict[str,Any] = {'date': mr['date']}
        for m in requested:
            if m == 'pe_ratio': out[m] = pe
            elif m == 'pb_ratio': out[m] = pb
            elif m == 'market_cap': out[m] = _clean(mr.get('IQ_MARKETCAP'))
            elif m == 'close_price': out[m] = _clean(mr.get('IQ_CLOSEPRICE'))
            elif m == 'adjusted_close': out[m] = _clean(mr.get('IQ_CLOSEPRICE_ADJ'))
        data.append(out)

    return {
        'success': True,
        'message': f'Valuation data retrieved from {start_date} to {end_date}',
        'elapsed_seconds': round(time.perf_counter()-start_time,3),
        'data': data,
    }

# Public: 股息政策
async def get_dividend_policy(stock_code: str,metrics: List[str],currency: str,start_date: str,end_date: str)->Dict[str,Any]:
    start_time = time.perf_counter()
    _validate_currency(currency)

    requested = list(dict.fromkeys(metrics))
    invalid = set(requested) - DIVIDEND_ALLOWED
    if invalid: raise HTTPException(status.HTTP_400_BAD_REQUEST,detail=f'Invalid metrics: {invalid}')

    mkt_props = {'startDate': start_date,'endDate': end_date,'currencyId': currency,'frequency': 'Daily','currencyConversionModeId': 'HISTORICAL'}
    pricing_t = _client.request('get_pricing_info_time_series',{'identifiers': [stock_code],'properties': mkt_props})
    fin_t = _fetch_api(stock_code,{'IQ_DIV_SHARE','IQ_CAL_Y','IQ_FY',_JOIN_KEY},currency,'IQ_FY-20')

    results = await asyncio.gather(pricing_t,fin_t,return_exceptions=True)

    # 年底取樣
    mkt_raw = []
    res0 = results[0]
    if isinstance(res0,list): mkt_raw.extend(res0)
    elif isinstance(res0,dict) and 'data' in res0: mkt_raw.extend(res0['data'])

    daily: Dict[str,Dict] = {}
    for row in mkt_raw:
        ds = row.get('date') or row.get('pricingDate') or row.get('asOfDate')
        dt = _parse_date(ds)
        if dt.year == 1: continue
        dk = dt.strftime('%Y-%m-%d')
        daily.setdefault(dk,{'_dt': dt}).update(row)

    yearly: Dict[str,Dict] = {}
    for dk,row in daily.items():
        dt = row['_dt']; ys = str(dt.year)
        if ys not in yearly or dt > yearly[ys]['_dt']:
            yearly[ys] = row; yearly[ys]['date'] = dk

    # 年財報
    fin_dict: Dict[str,float] = {}
    fin_res = results[1]
    if isinstance(fin_res,list):
        for r in fin_res:
            yr = r.get('IQ_CAL_Y') or r.get('IQ_FY')
            if yr is None: continue
            try: ys = str(int(str(yr).replace('Q','').strip()))
            except Exception: continue
            fin_dict[ys] = _to_f(r.get('IQ_DIV_SHARE'))

    data: List[Dict[str,Any]] = []
    for ys in sorted(yearly.keys()):
        mr = yearly[ys]
        close = _to_f(mr.get('IQ_CLOSEPRICE'))
        div = fin_dict.get(ys,0.0)
        dy = str(_safe_div(div*100,close)) if close > 0 else '0.0'

        out: Dict[str,Any] = {'date': mr['date']}
        for m in requested:
            if m == 'dividend_per_share': out[m] = str(div) if div else None
            elif m == 'daily_close_year': out[m] = _clean(mr.get('IQ_CLOSEPRICE'))
            elif m == 'dividend_yield': out[m] = dy
        data.append(out)

    return {
        'success': True,
        'message': f'Dividend policy retrieved from {start_date} to {end_date}',
        'elapsed_seconds': round(time.perf_counter()-start_time,3),
        'data': data,
    }
