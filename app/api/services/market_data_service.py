from fastapi import HTTPException,status
from typing import List,Dict,Any,Final,Set
import time

from app.utils.error_logger import ErrorLogger
from app.adapters.spgmi_client import SPGMIClient

E_LOGGER = ErrorLogger(service_name='market_data')
SPGMI_CLIENT = SPGMIClient()

class MarketDataConfig:
    ALLOWED_FIELDS: Final[frozenset] = frozenset({
        'asOfDate', # 資料日期: 該筆股價資訊的交易日期
        'IQ_CLOSEPRICE', # 原始收盤價: 當日收盤時的實際價格 (未經除權息調整)
        'IQ_CLOSEPRICE_ADJ', # 調整後收盤價: 考慮拆股與股利後的價格，回測或計算報酬率時應使用此欄位
        'IQ_VOLUME', # 成交量: 當日該股票的總交易股數
        'IQ_OPENPRICE', # 開盤價: 當日開盤第一筆交易的價格
        'IQ_HIGHPRICE', # 最高價: 當日盤中觸及的最高價格
        'IQ_LOWPRICE' # 最低價: 當日盤中觸及的最低價格
    })

    TARGET_ESTIMATE_FIELDS: Final[frozenset] = frozenset({
        # 分析師推薦與目標價
        'IQ_AVG_BROKER_REC_CIQ',       # 平均分析師推薦評級 (Broker Recommendation): 通常 1=強力買進, 5=賣出 (數值越低越好)
        'IQ_AVG_BROKER_REC_NO_CIQ',    # 參與評級的分析師人數 (Number of Brokers): 提供上述推薦的機構數量
        'IQ_PRICE_TARGET_CIQ',         # 平均目標價 (Price Target): 分析師預測的未來股價目標
        'IQ_TARGET_PRICE_NUM_CIQ',     # 提供目標價的分析師人數 (Number of Analysts for Target Price)
        # 預估估值倍數 Forward Valuation Multiples
        'IQ_PE_EXCL_FWD_CIQ',          # 預估本益比 (Forward P/E): 排除非常態項目的未來本益比
        'IQ_PBV_FWD_CIQ',              # 預估股價淨值比 (Forward P/BV): 未來股價淨值比
        'IQ_PRICE_CFPS_FWD_CIQ',       # 預估股價現金流量比 (Forward Price/Cash Flow Per Share): 衡量股價相對於未來每股現金流的比率
        'IQ_PEG_FWD_CIQ',              # 預估本益成長比 (Forward PEG Ratio): 考量成長性的本益比指標 (通常 <1 代表低估)
        'IQ_TEV_EBIT_FWD_CIQ',         # 預估企業價值倍數 (Forward TEV/EBIT): 企業價值對息稅前利潤的比率，常用於併購或比較不同資本結構的公司
        # 財務預估數據 Financial Estimates
        'IQ_EPS_NORM_EST_CIQ',         # 預估每股盈餘 (Normalized EPS Estimate): 排除一次性損益後的預估 EPS
        'IQ_REVENUE_EST_CIQ',          # 預估營收 (Revenue Estimate): 預估的總營業額
        'IQ_EBITDA_EST_CIQ'            # 預估 EBITDA (EBITDA Estimate): 預估息稅折舊攤銷前獲利
    })

    PERIOD_MAPPING: Final[List[str]] = ['IQ_FQ','IQ_FQ+1','IQ_FY','IQ_FY+1','IQ_NTM']

# 統一拋出 404 錯誤並寫入 log
async def _raise_404_no_data():
    exc = HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail='No data found for the specified parameters'
    )
    await E_LOGGER.log_and_raise(exc,error_code=status.HTTP_404_NOT_FOUND)

# 股票歷史價格時間序列資料
async def get_historical_stock_prices(
    tickers: List[str],
    start_date: str,
    end_date: str,
    currency: str = 'USD',
    frequency: str = 'DAILY'
)->Dict[str,Any]:
    """
    取得股票歷史價格時間序列資料
    
    - param tickers: 股票代碼
    - param start_date: 開始日期 (格式 MM/DD/YYYY, exp '12/01/2024')
    - param end_date: 結束日期 (格式 MM/DD/YYYY, exp '12/31/2024')
    - param currency: 幣別代碼 (預設 USD)
    - param frequency: 頻率 (DAILY, WEEKLY, MONTHLY... 預設 DAILY)
    """
    
    start_time = time.perf_counter()
    
    properties = {
        'startDate': start_date,
        'endDate': end_date,
        'frequency': frequency,
        'currencyId': currency,
        'currencyConversionModeId': 'HISTORICAL' # 鎖定
    }
    
    try:
        # 若連線失敗、Timeout 會在下方 except 捕捉為 500
        raw_data = await SPGMI_CLIENT.request(
            'get_pricing_info_time_series',
            {
                'identifiers': tickers,
                'properties': properties
            }
        )
        
        # 檢查資料有效性 return none or list
        if not raw_data:
            await _raise_404_no_data()
        
        if isinstance(raw_data,list) and len(raw_data) > 0:
            first_record = raw_data[0]
            # 檢查關鍵欄位是否為無效標記
            if first_record.get('IQ_CLOSEPRICE') == 'InvalidIdentifier':
                await _raise_404_no_data()
            if first_record.get('asOfDate') == ' ':
                await _raise_404_no_data()
        
        processed_data = []
        if isinstance(raw_data,list):
            processed_data = [
                {k: d[k] for k in MarketDataConfig.ALLOWED_FIELDS if k in d}
                for d in raw_data
            ]
        
        # 再次檢查清洗後的資料筆數 (避免清洗後變空)
        data_cnt = len(processed_data)
        if data_cnt == 0:
            await _raise_404_no_data()
        
        return {
            'success': True,
            'message': f'Successfully retrieved {data_cnt} records for {len(tickers)} ticker(s)',
            'elapsed_seconds': round(time.perf_counter()-start_time,3),
            'data': processed_data
        }
    except HTTPException:
        raise
    except Exception as e:
        await E_LOGGER.log_and_raise(e,error_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

# 分析師預估數據
async def get_estimates(tickers: List[str])->Dict[str,Any]:
    """
    取得分析師預估數據 (營收、EPS、EBITDA)
    """
    
    start_time = time.perf_counter()
    
    try:
        raw_data = await SPGMI_CLIENT.request(
            'get_estimates',
            {'identifiers': tickers}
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
                    mnemonic, _,_ = k.partition(' ')
                    # 白名單過濾
                    if mnemonic in MarketDataConfig.TARGET_ESTIMATE_FIELDS:
                        # S&P API 在無權限時會回傳 Not Entitled
                        if isinstance(v,str) and 'Not Entitled' in v:
                            permission_errors.add(mnemonic)
                            cleaned_row[mnemonic] = 'Not Entitled'
                            continue
                        
                        # 資料結構化
                        if isinstance(v,list) and len(v) == len(MarketDataConfig.PERIOD_MAPPING):
                            cleaned_row[mnemonic] = dict(zip(MarketDataConfig.PERIOD_MAPPING,v))
                        else:
                            cleaned_row[mnemonic] = v
                    else:
                        if mnemonic == 'Identifier':
                            continue
                        cleaned_row[mnemonic] = v
        
                if cleaned_row:
                    processed_data.append(cleaned_row)
        
        # 處理權限不足的 log, permission handling
        # if permission_errors:
        #     error_msg = f'Permission denied for fields: {permission_errors}'
        #     exc = HTTPException(
        #         status_code=status.HTTP_403_FORBIDDEN,
        #         detail=f'SPGMI Account not entitled: {error_msg}'
        #     )
        #     await E_LOGGER.log(exc,error_code=status.HTTP_403_FORBIDDEN)
        
        # final check
        data_cnt = len(processed_data)
        if data_cnt == 0:
            await _raise_404_no_data()
        
        elapsed = round(time.perf_counter()-start_time,3)
        msg = f'Successfully retrieved estimates for {len(tickers)} ticker(s)'
        
        if permission_errors:
            msg+=f'. Warning: User not entitled to {list(permission_errors)}'
        
        return {
            'success': True,
            'message': msg,
            'elapsed_seconds': elapsed,
            'data': processed_data
        }
    except HTTPException:
        raise
    except Exception as e:
        await E_LOGGER.log_and_raise(e,error_code=status.HTTP_500_INTERNAL_SERVER_ERROR)
