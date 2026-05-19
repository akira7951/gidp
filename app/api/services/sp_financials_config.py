from __future__ import annotations
from typing import Dict,Tuple,FrozenSet

# Meta 時間欄位
META_MAP: Tuple[Tuple[str,str],...] = (
    ('IQ_CAL_Y','calendar_year'),
    ('IQ_CAL_Q','calendar_quarter'),
    ('IQ_FY','fiscal_year'),
    ('IQ_FQ','fiscal_quarter')
)
META_API_KEYS:     FrozenSet[str] = frozenset(k for k,_ in META_MAP)
META_API_TO_USER:  Dict[str,str]  = {k: v for k,v in META_MAP}

# 特殊 metric: 需從 pricing API 取得
PRICING_METRIC = 'daily_close'

# Metric 定義 (user_key, sp_key, is_raw)
INCOME_STATEMENT_METRICS: Tuple[Tuple[str,str,bool],...] = (
    ('total_revenue',           'IQ_TOTAL_REV',                True),
    ('cost_of_revenue',         'IQ_COST_REV',                 True),
    ('gross_profit',            'IQ_GP',                       True),
    ('operating_expense',       'CUSTOM_OPER_EXP',             False),
    ('admin_expense',           'CUSTOM_ADMIN_EXP',            False),
    ('operating_income',        'IQ_OPER_INC',                 True),
    ('non_oper_income_expense', 'CUSTOM_NON_OPER_INC_EXP',    False),
    ('ebitda',                  'IQ_EBITDA',                   True),
    ('ebit',                    'IQ_EBIT',                     True),
    ('pretax_income',           'IQ_EBT',                      True),
    ('net_income',              'IQ_NI',                       True),
    ('net_income_total',        'IQ_NI_AVAIL_INCL',            True),
    ('net_income_parent',       'IQ_NI_COMPANY',               True),
    ('basic_eps',               'IQ_BASIC_EPS_EXCL',           True),
    ('diluted_eps',             'IQ_DILUT_EPS_EXCL',           True),
    ('normalized_eps',          'IQ_EPS_NORM',                 True),
    ('sales_marketing_exp',     'IQ_SALES_MARKETING',          True),
    ('rd_expense',              'IQ_RD_EXP',                   True),
    ('sga_total',               'IQ_SGA_SUPPL',                True),
    ('other_non_oper_exp',      'IQ_OTHER_NON_OPER_EXP_SUPPL',True),
    ('currency_gain',           'IQ_CURRENCY_GAIN',            True),
    ('interest_expense',        'IQ_INTEREST_EXP',             True),
    ('income_equity_method',    'IQ_INC_EQUITY',               True),
)
INCOME_STATEMENT_DEPS = frozenset({'IQ_GP','IQ_OPER_INC','IQ_SGA_SUPPL','IQ_SALES_MARKETING','IQ_EBT'})

BALANCE_SHEET_METRICS: Tuple[Tuple[str,str,bool],...] = (
    # 資產
    ('total_assets',          'IQ_TOTAL_ASSETS',      True),
    ('total_current_assets',  'IQ_TOTAL_CA',          True),
    ('non_current_assets',    'CUSTOM_NON_CURRENT_ASSETS', False),
    ('cash_equiv',            'IQ_CASH_EQUIV',        True),
    ('short_term_invest',     'IQ_ST_INVEST',         True),
    ('total_receivables',     'IQ_TOTAL_RECEIV',      True),
    ('inventory',             'IQ_INVENTORY',         True),
    ('long_term_invest',      'IQ_LT_INVEST',         True),
    ('property_plant_equip',  'IQ_GPPE',              True),
    ('intangible_assets',     'IQ_GW_INTAN',          True),
    # 負債
    ('total_liabilities',     'IQ_TOTAL_LIAB',        True),
    ('total_current_liab',    'IQ_TOTAL_CL',          True),
    ('non_current_liab',      'CUSTOM_NON_CURRENT_LIAB', False),
    ('short_term_debt',       'IQ_ST_DEBT',           True),
    ('accounts_payable',      'IQ_AP',                True),
    ('current_port_debt',     'IQ_CURRENT_PORT_DEBT', True),
    ('bonds_payable',         'CUSTOM_BONDS_PAYABLE', False),
    ('long_term_debt',        'IQ_LT_DEBT',           True),
    # 權益
    ('total_equity',          'IQ_TOTAL_EQUITY',      True),
    ('common_stock',          'IQ_COMMON',            True),
    ('additional_paid_in',    'IQ_APIC',              True),
    ('retained_earnings',     'IQ_RE',                True),
    ('other_equity',          'IQ_OTHER_EQUITY',      True),
    ('book_value_per_share',  'IQ_BV_SHARE',          True),
    # 合計
    ('total_debt',            'IQ_TOTAL_DEBT',        True),
    ('net_debt',              'IQ_NET_DEBT',          True),
)
BALANCE_SHEET_DEPS = frozenset({
    'IQ_TOTAL_ASSETS','IQ_TOTAL_CA','IQ_TOTAL_LIAB','IQ_TOTAL_CL',
    'IQ_SR_BONDS_NOTES','IQ_SUB_BONDS_NOTES',
})

CASH_FLOW_METRICS: Tuple[Tuple[str,str,bool],...] = (
    ('cash_from_operations',  'IQ_CASH_OPER',            True),
    ('depreciation',          'IQ_DA_CF',                True),
    ('amortization',          'IQ_ACCUM_AMORT_GW',       True),
    ('change_inventory',      'IQ_CHANGE_INVENTORY',     True),
    ('change_receivables',    'IQ_CHANGE_AR',            True),
    ('change_payables',       'IQ_CHANGE_AP',            True),
    ('cash_from_investing',   'IQ_CASH_INVEST',          True),
    ('capex',                 'IQ_CAPEX',                True),
    ('free_cash_flow',        'CUSTOM_FREE_CASH_FLOW',   False),
    ('cash_from_financing',   'IQ_CASH_FINAN',           True),
    ('total_debt_issued',     'IQ_TOTAL_DEBT_ISSUED',    True),
    ('total_debt_repaid',     'IQ_TOTAL_DEBT_REPAID',    True),
    ('net_change_in_cash',    'IQ_NET_CHANGE',           True),
)
CASH_FLOW_DEPS = frozenset({'IQ_CASH_OPER','IQ_CASH_INVEST'})

RATIOS_METRICS: Tuple[Tuple[str,str,bool],...] = (
    ('gross_margin',    'IQ_GROSS_MARGIN',   True),
    ('ebitda_margin',   'IQ_EBITDA_MARGIN',  True),
    ('net_margin',      'IQ_NI_MARGIN',      True),
    ('roa',             'IQ_RETURN_ASSETS',  True),
    ('roe',             'IQ_RETURN_EQUITY',  True),
    ('roic',            'IQ_RETURN_CAPITAL', True),
)
RATIOS_DEPS = frozenset()

CALCULATE_METRICS: Tuple[Tuple[str,str,bool],...] = (
    ('effective_tax_rate', 'IQ_EFFECT_TAX_RATE', True),
    ('book_value_per_share','IQ_BV_SHARE',       True),
    ('dividend_per_share', 'IQ_DIV_SHARE',       True),
)
CALCULATE_DEPS = frozenset()

PER_SHARE_METRICS: Tuple[Tuple[str,str,bool],...] = (
    ('basic_eps',         'IQ_BASIC_EPS_EXCL',  True),
    ('diluted_eps',       'IQ_DILUT_EPS_EXCL',  True),
    ('book_value_per_share','IQ_BV_SHARE',      True),
    ('ocf_per_share',     'CUSTOM_OCF_PER_SHARE',  False),
    ('fcf_per_share',     'CUSTOM_FCF_PER_SHARE',  False),
)
PER_SHARE_DEPS = frozenset({
    'IQ_BASIC_EPS_EXCL','IQ_NI_COMPANY','IQ_NI_AVAIL_INCL','IQ_CASH_OPER','IQ_CASH_INVEST',
})

ADVANCED_RATIOS_METRICS: Tuple[Tuple[str,str,bool],...] = (
    # 獲利能力
    ('gross_margin',          'IQ_GROSS_MARGIN',              True),
    ('op_margin',             'CUSTOM_OP_MARGIN',             False),
    ('ebt_margin',            'CUSTOM_EBT_MARGIN',            False),
    ('ni_margin',             'CUSTOM_NI_MARGIN',             False),
    ('ni_company_margin',     'CUSTOM_NI_COMPANY_MARGIN',     False),
    ('op_weight',             'CUSTOM_OP_WEIGHT',             False),
    ('oper_exp_ratio',        'CUSTOM_OPER_EXP_RATIO',        False),
    ('sales_marketing_ratio', 'CUSTOM_SALES_MARKETING_RATIO', False),
    ('admin_exp_ratio',       'CUSTOM_ADMIN_EXP_RATIO',       False),
    ('rd_exp_ratio',          'CUSTOM_RD_EXP_RATIO',          False),
    ('roe_company',           'CUSTOM_ROE_COMPANY',           False),
    ('roa_company',           'CUSTOM_ROA_COMPANY',           False),
    # 償債能力
    ('interest_coverage',     'CUSTOM_INTEREST_COVERAGE',     False),
    ('current_ratio',         'CUSTOM_CURRENT_RATIO',         False),
    ('quick_ratio',           'CUSTOM_QUICK_RATIO',           False),
    ('ocf_ratio',             'CUSTOM_OCF_RATIO',             False),
    # 財務結構
    ('debt_ratio',            'CUSTOM_DEBT_RATIO',            False),
    ('debt_equity_ratio',     'CUSTOM_DEBT_EQUITY_RATIO',     False),
    ('equity_debt_ratio',     'CUSTOM_EQUITY_DEBT_RATIO',     False),
    ('leverage_ratio',        'CUSTOM_LEVERAGE_RATIO',        False),
    ('lt_cap_to_gppe',        'CUSTOM_LT_CAP_TO_GPPE',       False),
    ('equity_ratio',          'CUSTOM_EQUITY_RATIO',          False),
    ('re_to_equity',          'CUSTOM_RE_TO_EQUITY',          False),
    ('apic_to_equity',        'CUSTOM_APIC_TO_EQUITY',        False),
)
ADVANCED_RATIOS_DEPS = frozenset({
    'IQ_TOTAL_REV','IQ_OPER_INC','IQ_EBT','IQ_NI_AVAIL_INCL','IQ_NI_COMPANY',
    'IQ_GP','IQ_SGA_SUPPL','IQ_SALES_MARKETING','IQ_RD_EXP','IQ_TOTAL_EQUITY',
    'IQ_TOTAL_ASSETS','IQ_EBIT','IQ_INTEREST_EXP','IQ_TOTAL_CA','IQ_TOTAL_CL',
    'IQ_INVENTORY','IQ_CASH_OPER','IQ_TOTAL_LIAB','IQ_LT_DEBT','IQ_SR_BONDS_NOTES',
    'IQ_SUB_BONDS_NOTES','IQ_GPPE','IQ_RE','IQ_APIC',
})

EFFICIENCY_METRICS: Tuple[Tuple[str,str,bool],...] = (
    ('asset_turnover',          'CUSTOM_ASSET_TURNOVER',          False),
    ('fixed_asset_turnover',    'CUSTOM_FIXED_ASSET_TURNOVER',    False),
    ('working_capital_turnover','CUSTOM_WORKING_CAPITAL_TURNOVER',False),
    ('inventory_turnover',      'CUSTOM_INVENTORY_TURNOVER',      False),
    ('receivables_turnover',    'CUSTOM_RECEIVABLES_TURNOVER',    False),
    ('payables_turnover',       'CUSTOM_PAYABLES_TURNOVER',       False),
    ('receivables_days',        'CUSTOM_RECEIVABLES_DAYS',        False),
    ('inventory_days',          'CUSTOM_INVENTORY_DAYS',          False),
    ('payables_days',           'CUSTOM_PAYABLES_DAYS',           False),
    ('cash_conversion_cycle',   'CUSTOM_CCC',                     False),
)
EFFICIENCY_DEPS = frozenset({
    'IQ_TOTAL_REV','IQ_COST_REV','IQ_TOTAL_ASSETS','IQ_GPPE',
    'IQ_TOTAL_CA','IQ_TOTAL_CL','IQ_INVENTORY','IQ_TOTAL_RECEIV','IQ_AP',
})

GROWTH_METRICS: Tuple[Tuple[str,str,bool],...] = (
    ('revenue_mom',         'CUSTOM_REV_MOM',          False),
    ('revenue_yoy_monthly', 'CUSTOM_REV_YOY_MONTHLY',  False),
    ('revenue_ytd_yoy',     'CUSTOM_REV_YTD_YOY',      False),
    ('revenue_yoy',         'CUSTOM_REV_YOY',           False),
    ('operating_income_yoy','CUSTOM_OP_INC_YOY',        False),
    ('net_income_yoy',      'CUSTOM_NI_YOY',            False),
)
GROWTH_DEPS = frozenset({'IQ_TOTAL_REV','IQ_OPER_INC','IQ_NI_AVAIL_INCL'})

# 市場資料
MARKET_PRICING_METRICS: Tuple[Tuple[str,str],...] = (
    ('close_price',     'IQ_CLOSEPRICE'),
    ('adjusted_close',  'IQ_CLOSEPRICE_ADJ'),
    ('open_price',      'IQ_OPENPRICE'),
    ('high_price',      'IQ_HIGHPRICE'),
    ('low_price',       'IQ_LOWPRICE'),
    ('volume',          'IQ_VOLUME'),
)
MARKET_INFO_METRICS: Tuple[Tuple[str,str],...] = (
    ('market_cap',          'IQ_MARKETCAP'),
    ('dividend_yield',      'IQ_DIVIDEND_YIELD'),
    ('shares_outstanding',  'IQ_SHARESOUTSTANDING'),
)

# 估值
VALUATION_METRICS: Tuple[Tuple[str,str,bool],...] = (
    ('pe_ratio',        'CUSTOM_PE_RATIO',      False),
    ('pb_ratio',        'CUSTOM_PB_RATIO',      False),
    ('market_cap',      'IQ_MARKETCAP',         True),
    ('close_price',     'IQ_CLOSEPRICE',        True),
    ('adjusted_close',  'IQ_CLOSEPRICE_ADJ',    True),
)

# ── 股息政策 ──
DIVIDEND_METRICS: Tuple[Tuple[str,str,bool],...] = (
    ('dividend_per_share', 'IQ_DIV_SHARE',           True),
    ('daily_close_year',   'DailyClose_byYear',      True),
    ('dividend_yield',     'CUSTOM_DIVIDEND_YIELD',   False),
)



# Report Registry — 啟動時預算查找表
class ReportConfig:
    __slots__ = ('metrics_def','deps','allowed','user_to_sp','sp_to_user','raw_sp','has_custom')

    def __init__(self,metrics_def: Tuple,deps: FrozenSet[str]):
        self.metrics_def = metrics_def
        self.deps = deps
        self.allowed:    FrozenSet[str] = frozenset(u for u,_,_ in metrics_def) | {PRICING_METRIC}
        self.user_to_sp: Dict[str,str]  = {u: s for u,s,_ in metrics_def}
        self.sp_to_user: Dict[str,str]  = {s: u for u,s,_ in metrics_def}
        self.raw_sp:     FrozenSet[str] = frozenset(s for _,s,r in metrics_def if r)
        self.has_custom: bool = any(not r for _,_,r in metrics_def)


REPORT_REGISTRY: Dict[str,ReportConfig] = {
    'income_statement':  ReportConfig(INCOME_STATEMENT_METRICS,  INCOME_STATEMENT_DEPS),
    'balance_sheet':     ReportConfig(BALANCE_SHEET_METRICS,     BALANCE_SHEET_DEPS),
    'cash_flow':         ReportConfig(CASH_FLOW_METRICS,         CASH_FLOW_DEPS),
    'ratios':            ReportConfig(RATIOS_METRICS,            RATIOS_DEPS),
    'calculate':         ReportConfig(CALCULATE_METRICS,         CALCULATE_DEPS),
    'per_share':         ReportConfig(PER_SHARE_METRICS,         PER_SHARE_DEPS),
    'advanced_ratios':   ReportConfig(ADVANCED_RATIOS_METRICS,   ADVANCED_RATIOS_DEPS),
    'efficiency':        ReportConfig(EFFICIENCY_METRICS,        EFFICIENCY_DEPS),
    'growth':            ReportConfig(GROWTH_METRICS,            GROWTH_DEPS)
}

# 市場資料查找表
MARKET_PRICING_SET:  FrozenSet[str] = frozenset(s for _,s in MARKET_PRICING_METRICS)
MARKET_INFO_SET:     FrozenSet[str] = frozenset(s for _,s in MARKET_INFO_METRICS)
MARKET_USER_TO_SP:   Dict[str,str]  = {u: s for u,s in (*MARKET_PRICING_METRICS,*MARKET_INFO_METRICS)}
MARKET_SP_TO_USER:   Dict[str,str]  = {s: u for u,s in (*MARKET_PRICING_METRICS,*MARKET_INFO_METRICS)}
MARKET_ALLOWED:      FrozenSet[str] = frozenset(MARKET_USER_TO_SP.keys())



# 股息查找表
DIVIDEND_ALLOWED:    FrozenSet[str] = frozenset(u for u,_,_ in DIVIDEND_METRICS)
DIVIDEND_USER_TO_SP: Dict[str,str]  = {u: s for u,s,_ in DIVIDEND_METRICS}

# 估值查找表
VALUATION_ALLOWED:    FrozenSet[str] = frozenset(u for u,_,_ in VALUATION_METRICS)
VALUATION_USER_TO_SP: Dict[str,str]  = {u: s for u,s,_ in VALUATION_METRICS}



# 幣別
SUPPORTED_CURRENCIES: FrozenSet[str] = frozenset({
    'USD','EUR','JPY','GBP','CNY','HKD','TWD',
    'KRW','AUD','CAD','CHF','SGD','INR','BRL','MXN',
})
