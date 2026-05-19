from fastapi import APIRouter,Query,Path
from typing import List
from enum import Enum

from app.api.services import sp_financials_service
from app.schemas.commonResponse import AppResponse

router = APIRouter()

class PeriodType(str,Enum):
    FY,FQ,CY,CQ = 'FY','FQ','CY','CQ'

STOCK_CODE_DESC = '股票代碼 (e.g. AAPL, TSLA, MSFT:NasdaqGS)'
CURRENCY_DESC = '幣別代碼 (e.g. USD, TWD, JPY)'
DATE_DESC = '日期格式 (MM/DD/YYYY, e.g. 01/01/2023)'

# Income Statement
@router.get('/financials/{stock_code}/income-statement',summary='損益表 (Income Statement)',response_model=AppResponse)
async def get_income_statement(
    stock_code: str = Path(...,description=STOCK_CODE_DESC),
    metrics: List[str] = Query(...,min_items=1,max_items=10,description='指定回傳欄位 (必填，最多10個)。例如: total_revenue, net_income'),
    currency: str = Query('USD',description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.FY,description='期間類型：FY (會計年度) / FQ (會計季度) / CY (日曆年) / CQ (日曆季)'),
    period_count: int = Query(10,ge=1,le=40,description='期間數量 (1~40)，例如 10 表示近 10 期'),
):
    """
    **取得歷史損益表數據**

    - **metrics** 為必填，單次最多 **10** 個指標
    - **period_type**: `FY` (會計年度) / `FQ` (會計季度) / `CY` (日曆年) / `CQ` (日曆季)
    - **currency**: 默認為 USD
    - **period_count**: 控制取回幾期，預設 10

    ### 📝 支援 Metrics 列表
    | 代碼 | 說明 | 備註 |
    | :--- | :--- | :--- |
    | `total_revenue` | 營業收入 (Total Revenue) | |
    | `cost_of_revenue` | 營業成本 | |
    | `gross_profit` | 毛利 (Gross Profit) | |
    | `operating_expense` | 營業費用 | 衍生計算 |
    | `admin_expense` | 管理費用 | 衍生計算 |
    | `operating_income` | 營業利益 (Operating Income) | |
    | `non_oper_income_expense` | 業外損益合計 | 衍生計算 |
    | `ebitda` | EBITDA | |
    | `ebit` | EBIT | |
    | `pretax_income` | 稅前淨利 | |
    | `net_income` | 淨利 (Net Income) | |
    | `net_income_total` | 本期淨利 | |
    | `net_income_parent` | 應屬母公司業主之淨利 | |
    | `basic_eps` | 基本每股盈餘 (EPS) | |
    | `diluted_eps` | 稀釋每股盈餘 (Diluted EPS) | |
    | `normalized_eps` | 正常化基本 EPS | |
    | `sales_marketing_exp` | 銷售/行銷費用 | |
    | `rd_expense` | 研發費用 (R&D) | |
    | `sga_total` | SG&A 總額 | |
    | `other_non_oper_exp` | 其他營業外收入/支出 | |
    | `currency_gain` | 匯兌損益 | |
    | `interest_expense` | 利息費用 | |
    | `income_equity_method` | 採權益法認列之損益 | |
    | `daily_close` | 期間收盤價 | |
    """
    return await sp_financials_service.get_income_statement(stock_code,metrics,currency,period_type.value,period_count)

# Balance Sheet
@router.get('/financials/{stock_code}/balance-sheet',summary='資產負債表 (Balance Sheet)',response_model=AppResponse)
async def get_balance_sheet(
    stock_code: str = Path(...,description=STOCK_CODE_DESC),
    metrics: List[str] = Query(...,min_items=1,max_items=10,description='指定回傳欄位 (必填，最多10個)。例如: total_assets, total_debt'),
    currency: str = Query('USD',description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.FY,description='期間類型：FY (會計年度) / FQ (會計季度) / CY (日曆年) / CQ (日曆季)'),
    period_count: int = Query(10,ge=1,le=40,description='期間數量 (1~40)'),
):
    """
    **取得歷史資產負債表數據**

    ### 📝 資產類 (Assets)
    | 代碼 | 說明 |
    | :--- | :--- |
    | `total_assets` | 資產總額 |
    | `total_current_assets` | 流動資產總額 |
    | `non_current_assets` | 非流動資產 (衍生計算) |
    | `cash_equiv` | 現金及約當現金 |
    | `short_term_invest` | 短期投資合計 |
    | `total_receivables` | 應收帳款與票據合計 |
    | `inventory` | 存貨 |
    | `long_term_invest` | 採用權益法之投資 |
    | `property_plant_equip` | 不動產、廠房及設備 |
    | `intangible_assets` | 無形資產 |

    ### 📝 負債類 (Liabilities)
    | 代碼 | 說明 |
    | :--- | :--- |
    | `total_liabilities` | 負債總額 |
    | `total_current_liab` | 流動負債總額 |
    | `non_current_liab` | 非流動負債 (衍生計算) |
    | `short_term_debt` | 短期借款 |
    | `accounts_payable` | 應付帳款與票據合計 |
    | `current_port_debt` | 一年內到期之長期負債 |
    | `bonds_payable` | 應付公司債 (衍生計算) |
    | `long_term_debt` | 長期借款 |

    ### 📝 權益類 (Equity)
    | 代碼 | 說明 |
    | :--- | :--- |
    | `total_equity` | 股東權益總額 |
    | `common_stock` | 股本 |
    | `additional_paid_in` | 資本公積 |
    | `retained_earnings` | 保留盈餘 |
    | `other_equity` | 其他權益項目 |
    | `book_value_per_share` | 每股淨值 |
    | `total_debt` | 總負債 |
    | `net_debt` | 淨負債 |
    | `daily_close` | 期間收盤價 |
    """
    return await sp_financials_service.get_balance_sheet(stock_code,metrics,currency,period_type.value,period_count)

# Cash Flow
@router.get('/financials/{stock_code}/cash-flow',summary='現金流量表 (Cash Flow)',response_model=AppResponse)
async def get_cash_flow(
    stock_code: str = Path(...,description=STOCK_CODE_DESC),
    metrics: List[str] = Query(...,min_items=1,max_items=10,description='指定回傳欄位 (必填，最多10個)。例如: free_cash_flow, capex'),
    currency: str = Query('USD',description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.FY,description='期間類型：FY (會計年度) / FQ (會計季度) / CY (日曆年) / CQ (日曆季)'),
    period_count: int = Query(10,ge=1,le=40,description='期間數量 (1~40)'),
):
    """
    **取得歷史現金流量表數據**

    ### 📝 支援 Metrics 列表
    | 代碼 | 說明 | 備註 |
    | :--- | :--- | :--- |
    | `cash_from_operations` | 營業活動現金流 | |
    | `depreciation` | 折舊費用 | |
    | `amortization` | 攤銷費用 | |
    | `change_inventory` | 存貨增減 | |
    | `change_receivables` | 應收帳款增減 | |
    | `change_payables` | 應付帳款增減 | |
    | `cash_from_investing` | 投資活動現金流 | |
    | `capex` | 取得不動產、廠房及設備 | |
    | `free_cash_flow` | 自由現金流 | 衍生計算 |
    | `cash_from_financing` | 籌資活動現金流 | |
    | `total_debt_issued` | 舉借長期借款 | |
    | `total_debt_repaid` | 償還長期借款 | |
    | `net_change_in_cash` | 本期現金增減 | |
    | `daily_close` | 期間收盤價 | |
    """
    return await sp_financials_service.get_cash_flow(stock_code,metrics,currency,period_type.value,period_count)

# Ratios
@router.get('/financials/{stock_code}/ratios',summary='財務比率 (Ratios)',response_model=AppResponse)
async def get_ratios(
    stock_code: str = Path(...,description=STOCK_CODE_DESC),
    metrics: List[str] = Query(...,min_items=1,max_items=10,description='指定回傳欄位 (必填，最多10個)。例如: gross_margin, roe'),
    currency: str = Query('USD',description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.FY,description='期間類型：FY (會計年度) / FQ (會計季度) / CY (日曆年) / CQ (日曆季)'),
    period_count: int = Query(10,ge=1,le=40,description='期間數量 (1~40)'),
):
    """
    **取得歷史財務比率數據**

    ### 📝 支援 Metrics 列表
    | 代碼 | 說明 |
    | :--- | :--- |
    | `gross_margin` | 毛利率 % |
    | `ebitda_margin` | EBITDA Margin % |
    | `net_margin` | 淨利率 % |
    | `roa` | 資產報酬率 (ROA) |
    | `roe` | 股東權益報酬率 (ROE) |
    | `roic` | 投資資本回報率 (ROIC) |
    | `daily_close` | 期間收盤價 |
    """
    return await sp_financials_service.get_ratios(stock_code,metrics,currency,period_type.value,period_count)

# Calculate
@router.get('/financials/{stock_code}/calculate',summary='衍生指標 (Calculate)',response_model=AppResponse)
async def get_calculate(
    stock_code: str = Path(...,description=STOCK_CODE_DESC),
    metrics: List[str] = Query(...,min_items=1,max_items=10,description='指定回傳欄位 (必填，最多10個)。例如: effective_tax_rate, book_value_per_share'),
    currency: str = Query('USD',description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.FY,description='期間類型：FY (會計年度) / FQ (會計季度) / CY (日曆年) / CQ (日曆季)'),
    period_count: int = Query(10,ge=1,le=40,description='期間數量 (1~40)'),
):
    """
    **取得衍生指標數據**

    ### 📝 支援 Metrics 列表
    | 代碼 | 說明 |
    | :--- | :--- |
    | `effective_tax_rate` | 有效稅率 |
    | `book_value_per_share` | 每股淨值 |
    | `dividend_per_share` | 單季現金股利 (每股) |
    | `daily_close` | 期間收盤價 |
    """
    return await sp_financials_service.get_calculate(stock_code,metrics,currency,period_type.value,period_count)

# Per Share
@router.get('/financials/{stock_code}/per-share',summary='每股指標 (Per Share)',response_model=AppResponse)
async def get_per_share(
    stock_code: str = Path(...,description=STOCK_CODE_DESC),
    metrics: List[str] = Query(...,min_items=1,max_items=10,description='指定回傳欄位 (必填，最多10個)。例如: basic_eps, ocf_per_share'),
    currency: str = Query('USD',description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.FY,description='期間類型：FY (會計年度) / FQ (會計季度) / CY (日曆年) / CQ (日曆季)'),
    period_count: int = Query(10,ge=1,le=40,description='期間數量 (1~40)'),
):
    """
    **取得歷史每股指標數據**

    ### 📝 支援 Metrics 列表
    | 代碼 | 說明 | 備註 |
    | :--- | :--- | :--- |
    | `basic_eps` | 每股盈餘 (Basic EPS) | |
    | `diluted_eps` | 稀釋每股盈餘 (Diluted EPS) | |
    | `book_value_per_share` | 每股淨值 | |
    | `ocf_per_share` | 每股營業現金流 | 衍生計算 |
    | `fcf_per_share` | 每股自由現金流 | 衍生計算 |
    | `daily_close` | 期間收盤價 | |
    """
    return await sp_financials_service.get_per_share(stock_code,metrics,currency,period_type.value,period_count)

# Advanced Ratios
@router.get('/financials/{stock_code}/advanced-ratios',summary='進階財務比率 (Advanced Ratios)',response_model=AppResponse)
async def get_advanced_ratios(
    stock_code: str = Path(...,description=STOCK_CODE_DESC),
    metrics: List[str] = Query(...,min_items=1,max_items=10,description='指定回傳欄位 (必填，最多10個)。例如: op_margin, roe_company'),
    currency: str = Query('USD',description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.FY,description='期間類型：FY (會計年度) / FQ (會計季度) / CY (日曆年) / CQ (日曆季)'),
    period_count: int = Query(10,ge=1,le=40,description='期間數量 (1~40)'),
):
    """
    **取得進階財務比率數據**

    ### 📝 獲利能力
    | 代碼 | 說明 |
    | :--- | :--- |
    | `gross_margin` | 毛利率 % |
    | `op_margin` | 營業利益率 % |
    | `ebt_margin` | 稅前淨利率 % |
    | `ni_margin` | 稅後淨利率 % |
    | `ni_company_margin` | 稅後淨利率 (母公司) % |
    | `op_weight` | 本業獲利比重 % |
    | `oper_exp_ratio` | 營業費用率 % |
    | `sales_marketing_ratio` | 推銷費用率 % |
    | `admin_exp_ratio` | 管理費用率 % |
    | `rd_exp_ratio` | 研發費用率 % |
    | `roe_company` | ROE (母公司) % |
    | `roa_company` | ROA (母公司) % |

    ### 📝 償債能力
    | 代碼 | 說明 |
    | :--- | :--- |
    | `interest_coverage` | 利息保障倍數 |
    | `current_ratio` | 流動比率 % |
    | `quick_ratio` | 速動比率 % |
    | `ocf_ratio` | 現金流量比率 % |

    ### 📝 財務結構
    | 代碼 | 說明 |
    | :--- | :--- |
    | `debt_ratio` | 負債比率 % |
    | `debt_equity_ratio` | 負債對權益比 % |
    | `equity_debt_ratio` | 權益對負債比率 % |
    | `leverage_ratio` | 槓桿比率 (總資產/權益) |
    | `lt_cap_to_gppe` | 長期資本佔固定設備比率 % |
    | `equity_ratio` | 淨值比率 % |
    | `re_to_equity` | 淨值含金量 (保留盈餘/淨值) % |
    | `apic_to_equity` | 資本公積/股東權益 % |
    | `daily_close` | 期間收盤價 |
    """
    return await sp_financials_service.get_advanced_ratios(stock_code,metrics,currency,period_type.value,period_count)

# Efficiency
@router.get('/financials/{stock_code}/efficiency',summary='經營能力 (Efficiency Ratios)',response_model=AppResponse)
async def get_efficiency_ratios(
    stock_code: str = Path(...,description=STOCK_CODE_DESC),
    metrics: List[str] = Query(...,min_items=1,max_items=10,description='指定回傳欄位 (必填，最多10個)。例如: asset_turnover, inventory_days'),
    currency: str = Query('USD',description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.FY,description='期間類型：FY (會計年度) / FQ (會計季度) / CY (日曆年) / CQ (日曆季)'),
    period_count: int = Query(10,ge=1,le=40,description='期間數量 (1~40)'),
):
    """
    **取得歷史經營能力指標數據**

    ### 📝 支援 Metrics 列表
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `asset_turnover` | 總資產週轉率 | 營收 / 平均總資產 |
    | `fixed_asset_turnover` | 固定資產週轉率 | 營收 / 平均固定資產 |
    | `working_capital_turnover` | 營運資金週轉率 | 營收 / 平均營運資金 |
    | `inventory_turnover` | 存貨週轉率 | 營收成本 / 平均存貨 |
    | `receivables_turnover` | 應收帳款週轉率 | 營收 / 平均應收帳款 |
    | `payables_turnover` | 應付帳款週轉率 | 營收成本 / 平均應付帳款 |
    | `receivables_days` | 應收帳款週轉天數 | 期間天數 / 應收帳款週轉率 |
    | `inventory_days` | 存貨週轉天數 | 期間天數 / 存貨週轉率 |
    | `payables_days` | 應付帳款週轉天數 | 期間天數 / 應付帳款週轉率 |
    | `cash_conversion_cycle` | 現金轉換循環 (CCC) | 應收天數 + 存貨天數 - 應付天數 |
    | `daily_close` | 期間收盤價 | |
    """
    return await sp_financials_service.get_efficiency(stock_code,metrics,currency,period_type.value,period_count)

# Growth
@router.get('/financials/{stock_code}/growth',summary='成長能力 (Growth Ratios)',response_model=AppResponse)
async def get_growth_ratios(
    stock_code: str = Path(...,description=STOCK_CODE_DESC),
    metrics: List[str] = Query(...,min_items=1,max_items=10,description='指定回傳欄位 (必填，最多10個)。例如: revenue_yoy, net_income_yoy'),
    currency: str = Query('USD',description=CURRENCY_DESC),
    period_type: PeriodType = Query(PeriodType.FY,description='期間類型：FY (會計年度) / FQ (會計季度) / CY (日曆年) / CQ (日曆季)'),
    period_count: int = Query(10,ge=1,le=40,description='期間數量 (1~40)'),
):
    """
    **取得歷史成長能力指標數據**

    ### 📝 支援 Metrics 列表
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `revenue_mom` | 營收月增率 (MoM) | (當季轉月營收 - 3個月前) / 3個月前 |
    | `revenue_yoy_monthly` | 營收年增率 (YoY) | (當季轉月營收 - 1年前) / 1年前 |
    | `revenue_ytd_yoy` | 累計營收年增率 (YTD YoY) | 近12個月總和 vs 去年同期 |
    | `revenue_yoy` | 營業收入年增率 | (當期 - 去年同期) / 去年同期 |
    | `operating_income_yoy` | 營業利益年增率 | (當期 - 去年同期) / 去年同期 |
    | `net_income_yoy` | 稅後淨利年增率 | (當期 - 去年同期) / 去年同期 |
    | `daily_close` | 期間收盤價 | |
    """
    return await sp_financials_service.get_growth(stock_code,metrics,currency,period_type.value,period_count)

# Market
@router.get('/financials/{stock_code}/market',summary='市場資料 (Market)',response_model=AppResponse)
async def get_market(
    stock_code: str = Path(...,description=STOCK_CODE_DESC),
    metrics: List[str] = Query(...,min_items=1,max_items=10,description='指定回傳欄位 (必填，最多10個)。例如: close_price, market_cap'),
    currency: str = Query('USD',description=CURRENCY_DESC),
    start_date: str = Query('01/01/2025',description=f'開始日期 {DATE_DESC}'),
    end_date: str = Query('12/31/2025',description=f'結束日期 {DATE_DESC}'),
):
    """
    **取得市場資料數據**

    ### 📝 支援 Metrics 列表
    | 代碼 | 說明 |
    | :--- | :--- |
    | `close_price` | 每日收盤價 |
    | `adjusted_close` | 每日調整後股價 |
    | `open_price` | 每日開盤價 |
    | `high_price` | 每日最高價 |
    | `low_price` | 每日最低價 |
    | `volume` | 每日成交股數 |
    | `market_cap` | 市值 |
    | `dividend_yield` | 股利殖利率 |
    | `shares_outstanding` | 流通在外股數 |
    """
    return await sp_financials_service.get_market(stock_code,metrics,currency,start_date,end_date)

# Valuation
@router.get('/financials/{stock_code}/valuation',summary='股票估值 (Valuation)',response_model=AppResponse)
async def get_valuation(
    stock_code: str = Path(...,description=STOCK_CODE_DESC),
    metrics: List[str] = Query(...,min_items=1,max_items=10,description='指定回傳欄位 (必填，最多10個)'),
    currency: str = Query('USD',description=CURRENCY_DESC),
    start_date: str = Query('01/01/2020',description=f'開始日期 {DATE_DESC}'),
    end_date: str = Query('12/31/2025',description=f'結束日期 {DATE_DESC}'),
):
    """
    **取得歷史股票估值數據 (月頻率)**

    系統會自動抓取每日股價並取每月最後一個交易日，對應當時季報資料進行估值計算。

    ### 📝 支援 Metrics 列表
    | 代碼 | 說明 | 計算方式 |
    | :--- | :--- | :--- |
    | `pe_ratio` | 本益比 (P/E) | 月底調整後收盤價 / 近四季 EPS (TTM) |
    | `pb_ratio` | 股價淨值比 (P/B) | 月底調整後收盤價 / 當季每股淨值 |
    | `market_cap` | 總市值 | 月底總市值 |
    | `close_price` | 月底收盤價 | |
    | `adjusted_close` | 月底調整後收盤價 | |
    """
    return await sp_financials_service.get_valuation(stock_code,metrics,currency,start_date,end_date)

# Dividend Policy
@router.get('/financials/{stock_code}/dividend-policy',summary='股息政策 (Dividend Policy)',response_model=AppResponse)
async def get_dividend_policy(
    stock_code: str = Path(...,description=STOCK_CODE_DESC),
    metrics: List[str] = Query(...,min_items=1,max_items=10,description='指定回傳欄位 (必填，最多10個)'),
    currency: str = Query('USD',description=CURRENCY_DESC),
    start_date: str = Query('01/01/2015',description=f'開始日期 {DATE_DESC}'),
    end_date: str = Query('12/31/2025',description=f'結束日期 {DATE_DESC}'),
):
    """
    **取得歷史股息政策數據 (年頻率)**

    系統會自動取每年度最後一個交易日的收盤價，對應當年度現金股利進行計算。

    ### 📝 支援 Metrics 列表
    | 代碼 | 說明 |
    | :--- | :--- |
    | `dividend_per_share` | 現金股息 (每股) |
    | `daily_close_year` | 年底收盤價 |
    | `dividend_yield` | 殖利率 |
    """
    return await sp_financials_service.get_dividend_policy(stock_code,metrics,currency,start_date,end_date)
