from dataclasses import dataclass
from typing import Callable,Optional

from app.api.services import(
    sync_data_service,
    sync_company_service,
    sync_description_service,
    sync_competitor_service,
    sync_product_service,
    sync_corporate_service,
    sync_twse_stock_service
)

TYPE_ETL = 'etl'
TYPE_DB = 'db'

@dataclass
class JobConfig:
    id: str
    func: Callable
    job_type: str # 'etl' or 'db'
    # 時間設定
    hour: Optional[int] = None
    minute: Optional[int] = 0 # default 0 min
    day_of_week: Optional[str] = None # exp: 'sat','mon-fri'
    day: Optional[str] = None # exp: '1','last'
    month: Optional[str] = None # exp: '1','3,6,9,12'
    
    name: Optional[str] = None
    
    def __post_init__(self):
        if not self.name:
            self.name = self.id

SCHEDULE_JOBS = [
    # --- 大資料群 ---
    JobConfig(id='sync_company_data',func=sync_company_service.sync_company_data,job_type=TYPE_ETL,hour=0,minute=5), # 企業基本資料
    JobConfig(id='sync_description',func=sync_description_service.sync_description,job_type=TYPE_ETL,hour=4,minute=30), # 企業長短簡介
    
    # --- 小資料群 ---
    JobConfig(id='sync_twse_stocks',func=sync_twse_stock_service.sync_twse_stocks,job_type=TYPE_DB,hour=5,minute=0), # 同步爬蟲TWSE上市上櫃清單
    JobConfig(id='country_data_sync',func=sync_data_service.country_data,job_type=TYPE_ETL,hour=5,minute=10), # 國家代碼
    JobConfig(id='exchange_info',func=sync_data_service.exchange_info,job_type=TYPE_ETL,hour=5,minute=10), # 交易所代碼
    JobConfig(id='simple_industry_sync',func=sync_data_service.simple_industry,job_type=TYPE_ETL,hour=5,minute=10), # 產業清單
    JobConfig(id='sync_status_and_type',func=sync_data_service.sync_status_and_type,job_type=TYPE_ETL,hour=5,minute=10), # 狀態與類別清單
    JobConfig(id='sync_tickers',func=sync_data_service.sync_tickers,job_type=TYPE_ETL,hour=5,minute=15), # Tickers
    JobConfig(id='sync_corporate_events',func=sync_corporate_service.sync_corporate_events,job_type=TYPE_ETL,hour=5,minute=20), # 企業事件&未來事件
    
    # --- 中資料群 ---
    JobConfig(id='sync_competitor',func=sync_competitor_service.sync_competitor,job_type=TYPE_ETL,hour=5,minute=30), # 企業競者
    JobConfig(id='sync_product',func=sync_product_service.sync_product,job_type=TYPE_ETL,hour=5,minute=40), # 企業產品
]
