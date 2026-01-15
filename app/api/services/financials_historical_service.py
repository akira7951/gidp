from fastapi import HTTPException,status
from typing import List,Final,Set
import time

from app.utils.error_logger import ErrorLogger
from app.adapters.spgmi_client import SPGMIClient

E_LOGGER = ErrorLogger(service_name='financial_data')
SPGMI_CLIENT = SPGMIClient()

class FinancialsConfig:
    FINANCIAL_FIELDS: Final[frozenset] = frozenset({
        # 期間與中繼資料
        'IQ_CAL_Y', # 曆年 Calendar Year
        'IQ_CAL_Q' # 曆季 Calendar Quarter
        'IQ_FY', # 財政年度 Fiscal Year
        'IQ_FQ', # 財政季度 Fiscal Quarter
        'IQ_REPORT_DATE', # 財報發布日
        
        # 損益表 Income Statement
        'IQ_TOTAL_REV', # 總營收 Total Revenue
        'IQ_GP', # 毛利 Gross Profit
        'IQ_OPER_INC', # 營業利益 Operating Income
        'IQ_EBITDA', # 稅前息前折舊攤銷前獲利 EBITDA
        'IQ_EBIT', # 稅前息前獲利 EBIT
        'IQ_NI', # 淨利 Net Income
        'IQ_EPS_BASIC', # 基本每股盈餘
        'IQ_EPS_DILUTED', # 稀釋每股盈餘
        
        # 資產負債表 Balance Sheet
        'IQ_TOTAL_ASSETS', # 總資產
        'IQ_TOTAL_LIAB', # 總負債
        'IQ_TOTAL_EQUITY', # 股東權益總額
        'IQ_CASH_EQUIV', # 現金及約當現金
        'IQ_TOTAL_DEBT', # 總債務 Total Debt
        'IQ_NET_DEBT', # 淨債務 Net Debt
        'IQ_BV_SHARE', # 每股淨值 Book Value/Share
        
        # 現金流量表 Cash Flow
        'IQ_CASH_OPER', # 營業現金流
        'IQ_CASH_INVEST', # 投資現金流
        'IQ_CASH_FINAN', # 籌資現金流
        'IQ_CAPEX', # 資本支出 Capital Expenditures
        'IQ_FCF', # 自由現金流 Free Cash Flow
        
        # 比率 Ratios
        'IQ_GROSS_MARGIN', # 毛利率 %
        'IQ_EBITDA_MARGIN', # EBITDA Margin %
        'IQ_NI_MARGIN', # 淨利率 %
        'IQ_RETURN_ASSETS', # 資產報酬率 ROA
        'IQ_RETURN_EQUITY', # 股東權益報酬率 ROE
        'IQ_RETURN_CAPITAL' # 投資資本回報率 ROIC
    })
    
    SUPPORTED_CURRENCIES: Final[frozenset] = frozenset({
        'USD','EUR','JPY','GBP','CNY','HKD','TWD','KRW',
        'AUD','CAD','CHF','SGD','INR','BRL','MXN'
    })

async def _raise_404_no_data():
    exc = HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail='No data found for the specified parameters'
    )
    await E_LOGGER.log_and_raise(exc,error_code=status.HTTP_404_NOT_FOUND)

# 歷史財報資料
async def get_financials_historical(
    identifiers: List[str],
    mnemonics: List[str],
    currency: str = 'USD',
    period_type: str = 'IQ_FY-10'
):
    """抓取歷史財報（損益表、資產負債表、現金流量表、衍生指標、期間資訊）"""
    
    start_time = time.perf_counter()
    
    # column verify
    requested_fields = set(mnemonics)
    invalid_fields = requested_fields-FinancialsConfig.FINANCIAL_FIELDS
    if invalid_fields:
        exc = HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f'Request contains unsupported financial mnemonics: {invalid_fields}'
        )
        E_LOGGER.log_and_raise(exc,error_code=status.HTTP_400_BAD_REQUEST)
    
    # currency verify
    if currency not in FinancialsConfig.SUPPORTED_CURRENCIES:
        exc = HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f'Unsupported currency: {currency}. Supported: {list(FinancialsConfig.SUPPORTED_CURRENCIES)}'
        )
    
    properties = {
        'currencyId': currency,
        'currencyConversionModeId': 'HISTORICAL', # 固定用歷史匯率
        'periodType': period_type
    }
    
    try:
        raw_data = await SPGMI_CLIENT.request(
            'get_financials_historical',
            {
                'identifiers': identifiers,
                'mnemonics': mnemonics,
                'properties': properties
            }
        )
        
        if not raw_data:
            await _raise_404_no_data()
        
        processed_data = []
        permission_errors: Set[str] = set()
        
        if isinstance(raw_data,list):
            for row in raw_data:
                cleaned_row = {}
                
                if 'Identifier' in row:
                    cleaned_row['Identifier'] = row['Identifier']
                
                for k,v in row.items():
                    if isinstance(v, str) and any(err in v for err in ['Not Entitled','InvalidIdentifier','InvalidTimePeriod','InvalidTimeperiodtype']):
                        permission_errors.add(k)
                        continue
                    
                    if k in mnemonics or k == 'Identifier':
                        cleaned_row[k] = v
                
                if cleaned_row:
                    processed_data.append(cleaned_row)
        
        data_cnt = len(processed_data)
        if data_cnt == 0:
            await _raise_404_no_data()
        
        msg = f'Successfully retrieved financials for {len(identifiers)} ticker(s)'
        if permission_errors:
            msg += f'. Warning: Issues with fields {list(permission_errors)} (Check entitlements or period_type)'
        
        return {
            'success': True,
            'message': msg,
            'elapsed_seconds': round(time.perf_counter()-start_time,3),
            'data': processed_data
        }
    except HTTPException:
        raise
    except Exception as e:
        await E_LOGGER.log_and_raise(e,error_code=status.HTTP_500_INTERNAL_SERVER_ERROR)
