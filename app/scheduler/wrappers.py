import logging,asyncio,multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
from typing import Callable

logger = logging.getLogger(__name__)

def _isolated_etl_runner(task_func_module: str,task_func_name: str,task_name: str):
    """在Process 中執行 ETL 確保記憶體用完即丟"""
    import importlib
    from app.core.database import AsyncSessionLocal
    from app.adapters.snowflake_client import snowflake_client
    
    module = importlib.import_module(task_func_module)
    task_func = getattr(module,task_func_name)
    
    async def _run():
        try:
            async with AsyncSessionLocal() as db:
                sf_engine = snowflake_client.engine
                result = await task_func(sf_engine,db)
                msg = result.get('message','Success') if isinstance(result,dict) else 'Completed'
                print(f'[{task_name}] ETL Task completed: {msg}')
        except Exception as e:
            print(f'[{task_name}] ETL Task failed: {str(e)}')
            raise e
    
    asyncio.run(_run())

def _isolated_db_runner(task_func_module: str,task_func_name: str,task_name: str):
    import importlib
    from app.core.database import AsyncSessionLocal
    
    module = importlib.import_module(task_func_module)
    task_func = getattr(module,task_func_name)
    
    async def _run():
        try:
            async with AsyncSessionLocal() as db:
                result = await task_func(db)
                msg = result.get('message','Success') if isinstance(result,dict) else 'Completed'
                print(f'[{task_name}] DB Task completed: {msg}')
        except Exception as e:
            print(f'[{task_name}] DB Task failed: {str(e)}')
            raise e
    
    asyncio.run(_run())

# snowflake + db
async def run_etl_task(task_func: Callable,task_name: str)->None:
    """需要同時存取 Snowflake & mysql 的任務"""
    loop = asyncio.get_running_loop()
    module_name = task_func.__module__
    func_name = task_func.__name__
    
    logger.info(f'Spawning isolated process for ETL task: {task_name}')
    
    try:
        with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),max_tasks_per_child=1) as pool:
            await loop.run_in_executor(
                pool,_isolated_etl_runner,module_name,func_name,task_name
            )
        logger.info(f'[{task_name}] ETL Process destroyed. Memory fully reclaimed')
    except Exception as e:
        logger.error(f'[{task_name}] ETL Task failed: {str(e)}',exc_info=True)

# only db
async def run_db_task(task_func: Callable,task_name: str)->None:
    """只需要 mysql 的任務"""
    loop = asyncio.get_running_loop()
    module_name = task_func.__module__
    func_name = task_func.__name__
    
    logger.info(f'Spawning isolated process for DB task: {task_name}')
    
    try:
        with ProcessPoolExecutor(max_workers=1,mp_context=mp.get_context('spawn'),max_tasks_per_child=1) as pool:
            await loop.run_in_executor(
                pool,_isolated_db_runner,module_name,func_name,task_name
            )
        logger.info(f'[{task_name}] DB Process destroyed. Memory fully reclaimed')
    except Exception as e:
        logger.error(f'[{task_name}] DB Process failed: {str(e)}',exc_info=True)

# in-process async（支援 asyncio.create_task 背景任務）
async def run_async_task(task_func: Callable,task_name: str)->None:
    """在主進程 event loop 內直接執行，背景 create_task 不會被 kill"""
    from app.core.database import AsyncSessionLocal

    logger.info(f'Running async task in main process: {task_name}')

    try:
        async with AsyncSessionLocal() as db:
            result = await task_func(db)
            msg = result.get('message','Success') if isinstance(result,dict) else 'Completed'
            logger.info(f'[{task_name}] Async task completed: {msg}')
    except Exception as e:
        logger.error(f'[{task_name}] Async task failed: {str(e)}',exc_info=True)
