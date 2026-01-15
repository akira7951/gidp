import logging
from typing import Callable
from app.core.database import AsyncSessionLocal
from app.adapters.snowflake_client import snowflake_client

logger = logging.getLogger(__name__)

# snowflake + db
async def run_etl_task(task_func: Callable,task_name: str)->None:
    """需要同時存取 Snowflake & mysql 的任務"""
    try:
        async with AsyncSessionLocal() as db:
            sf_engine = snowflake_client.engine
            result = await task_func(sf_engine,db)
            
            msg = result.get('message','Success') if isinstance(result,dict) else 'Completed'
            logger.info(f'[{task_name}] ETL Task completed: {msg}')
    except Exception as e:
        logger.error(f'[{task_name}] ETL Task failed: {str(e)}',exc_info=True)

# only db
async def run_db_task(task_func: Callable,task_name: str)->None:
    """只需要 mysql 的任務"""
    try:
        async with AsyncSessionLocal() as db:
            result = await task_func(db)
            
            msg = result.get('message','Success') if isinstance(result,dict) else 'Completed'
            logger.info(f'[{task_name}] DB Task completed: {msg}')
    except Exception as e:
        logger.error(f'[{task_name}] DB Task failed: {str(e)}',exc_info=True)
