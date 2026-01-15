from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from pytz import timezone
from typing import Callable
import logging

from app.core.config import TIME_ZONE
from app.core.database import AsyncSessionLocal
from app.adapters.snowflake_client import snowflake_client

from app.api.services import (
    sync_data_service,
    sync_company_service,
    sync_description_service,
    sync_competitor_service,
    sync_product_service,
    sync_corporate_service,
    sync_twse_stock_service
)

logger = logging.getLogger(__name__)
scheduler = AsyncIOScheduler(timezone=timezone(TIME_ZONE))

async def _run_sync_task(task_func: Callable,task_name: str):
    try:
        async with AsyncSessionLocal() as db:
            sf_engine = snowflake_client.engine
            result = await task_func(sf_engine,db)
            logger.info(f'[{task_name}] Task completed: {result.get("message","Success")}')
    except Exception as e:
        logger.error(f'[{task_name}] Task failed: {str(e)}',exc_info=True)

async def _run_db_task(task_func: Callable,task_name: str):
    try:
        async with AsyncSessionLocal() as db:
            result = await task_func(db)
            logger.info(f'[{task_name}] Task completed: {result.get("message","Success")}')
    except Exception as e:
        logger.error(f'[{task_name}] Task failed: {str(e)}',exc_info=True)

async def init_scheduler():
    # 最大怪獸：公司基本資料
    scheduler.add_job(_run_sync_task,CronTrigger(hour=0,minute=5),args=[sync_company_service.sync_company_data,'sync_company_data'],id='sync_company_data',replace_existing=True) # 企業基本資料
    scheduler.add_job(_run_sync_task,CronTrigger(hour=4,minute=30),args=[sync_description_service.sync_description,'sync_description'],id='sync_description',replace_existing=True) # 企業長短簡介
    # 小資料群
    scheduler.add_job(_run_db_task,CronTrigger(hour=5,minute=0),args=[sync_twse_stock_service.sync_twse_stocks,'sync_twse_stocks'],id='sync_twse_stocks',replace_existing=True) # 同步爬蟲TWSE上市上櫃清單
    scheduler.add_job(_run_sync_task,CronTrigger(hour=5,minute=10),args=[sync_data_service.country_data,'country_data'],id='country_data_sync',replace_existing=True) # 國家代碼
    scheduler.add_job(_run_sync_task,CronTrigger(hour=5,minute=10),args=[sync_data_service.exchange_info,'exchange_info'],id='exchange_info',replace_existing=True) # 交易所代碼
    scheduler.add_job(_run_sync_task,CronTrigger(hour=5,minute=10),args=[sync_data_service.simple_industry,'simple_industry'],id='simple_industry_sync',replace_existing=True) # 產業清單
    scheduler.add_job(_run_sync_task,CronTrigger(hour=5,minute=10),args=[sync_data_service.sync_status_and_type,'sync_status_and_type'],id='sync_status_and_type',replace_existing=True) # 狀態與類別清單
    scheduler.add_job(_run_sync_task,CronTrigger(hour=5,minute=15),args=[sync_data_service.sync_tickers,'sync_tickers'],id='sync_tickers',replace_existing=True) # Tickers
    scheduler.add_job(_run_sync_task,CronTrigger(hour=5,minute=20),args=[sync_corporate_service.sync_corporate_events,'sync_corporate_events'],id='sync_corporate_events',replace_existing=True) # 企業事件&未來事件
    # 中資料群
    scheduler.add_job(_run_sync_task,CronTrigger(hour=5,minute=30),args=[sync_competitor_service.sync_competitor,'sync_competitor'],id='sync_competitor',replace_existing=True) # 企業競者
    scheduler.add_job(_run_sync_task,CronTrigger(hour=5,minute=40),args=[sync_product_service.sync_product,'sync_product'],id='sync_product',replace_existing=True) # 企業產品
    
    scheduler.start()
    logger.info('✅ Scheduler started')

async def shutdown_scheduler():
    scheduler.shutdown(wait=False)
    logger.info('🛑 Scheduler stopped')
