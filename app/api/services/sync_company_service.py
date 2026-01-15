from fastapi import HTTPException,status
from sqlalchemy import text,Engine
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError
from typing import List,Dict,Any,Optional
from datetime import date
import asyncio,logging,time

from app.utils.time import TimeService
from app.utils.job_tracker import AsyncJobTracker
from app.utils.error_logger import ErrorLogger
from app.models.company import Company

E_LOGGER = ErrorLogger(service_name='sync_company')
logger = logging.getLogger(__name__)

class _CompanyConfig:
    SQL_ALL_COMPANIES = """
        SELECT 
            COMPANYID AS "COMPANYID",
            COMPANYNAME AS "COMPANYNAME",
            CITY AS "CITY",
            COMPANYSTATUSTYPEID AS "COMPANYSTATUSTYPEID",
            COMPANYTYPEID AS "COMPANYTYPEID",
            OFFICEFAXVALUE AS "OFFICEFAXVALUE",
            OFFICEPHONEVALUE AS "OFFICEPHONEVALUE",
            OTHERPHONEVALUE AS "OTHERPHONEVALUE",
            SIMPLEINDUSTRYID AS "SIMPLEINDUSTRYID",
            STREETADDRESS AS "STREETADDRESS",
            STREETADDRESS2 AS "STREETADDRESS2",
            STREETADDRESS3 AS "STREETADDRESS3",
            STREETADDRESS4 AS "STREETADDRESS4",
            COUNTRYID AS "COUNTRYID",
            YEARFOUNDED AS "YEARFOUNDED",
            MONTHFOUNDED AS "MONTHFOUNDED",
            DAYFOUNDED AS "DAYFOUNDED",
            ZIPCODE AS "ZIPCODE",
            WEBPAGE AS "WEBPAGE"
        FROM CIQCOMPANY
        ORDER BY COMPANYID
    """

def get_val(row: Any,key: str)->Any:
    try:
        return row[key]
    except KeyError:
        try:
            return row[key.upper()]
        except KeyError:
            try:
                return row[key.lower()]
            except KeyError:
                raise KeyError(f"Column '{key}' not found.")

def _map_row_to_dict(row: Any)->Dict[str,Any]:
    try:
        addr = {
            'street1': get_val(row,'STREETADDRESS'),
            'street2': get_val(row,'STREETADDRESS2'),
            'street3': get_val(row,'STREETADDRESS3'),
            'street4': get_val(row,'STREETADDRESS4')
        }

        founded: Optional[date] = None
        year_val = get_val(row,'YEARFOUNDED')
        
        if year_val:
            try:
                m_val = get_val(row,'MONTHFOUNDED')
                d_val = get_val(row,'DAYFOUNDED')
                
                y = int(year_val)
                m = int(m_val) if m_val is not None else 1
                d = int(d_val) if d_val is not None else 1
                
                founded = date(y,m,d)
            except (ValueError,TypeError):
                founded = None

        return {
            'company_id': get_val(row,'COMPANYID'),
            'company_name': get_val(row,'COMPANYNAME'),
            'status': get_val(row,'COMPANYSTATUSTYPEID'),
            'type': get_val(row,'COMPANYTYPEID'),
            'fax': get_val(row,'OFFICEFAXVALUE'),
            'phone': get_val(row,'OFFICEPHONEVALUE') or get_val(row,'OTHERPHONEVALUE'),
            'addr': addr,
            'founded': founded,
            'webpage': get_val(row,'WEBPAGE'),
            'zip_code': get_val(row,'ZIPCODE'),
            'country_id': get_val(row,'COUNTRYID'),
            'industry_id': get_val(row,'SIMPLEINDUSTRYID'),
            'city': get_val(row,'CITY'),
            'updated_at': TimeService.taipei_now()
        }
    except KeyError as e:
        logger.error(f'Mapping Error: Missing column {str(e)}')
        raise e

async def _batch_upsert(db: AsyncSession,model: Any,records: List[dict])->int:
    if not records: return 0

    try:
        table = model.__table__
        stmt = mysql_insert(table).values(records)
        
        update_dict = {
            c.name: c
            for c in stmt.inserted
            if c.name not in ['id','company_id','created_at']
        }
        
        on_duplicate_stmt = stmt.on_duplicate_key_update(update_dict)
        await db.execute(on_duplicate_stmt)
             
        return len(records)
        
    except SQLAlchemyError as e:
        logger.error(f'Batch upsert failed: {str(e)}')
        raise e

def _producer_task(
    sf_engine: Engine,
    sql: str,
    queue: asyncio.Queue,
    chunk_size: int,
    loop: asyncio.AbstractEventLoop
):
    try:
        with sf_engine.connect() as conn:
            result = conn.execute(text(sql).execution_options(stream_results=True))
            result_mapping = result.mappings()

            while True:
                rows = result_mapping.fetchmany(chunk_size)
                if not rows:
                    break
                
                mapped_batch = [_map_row_to_dict(row) for row in rows]
                
                fut = asyncio.run_coroutine_threadsafe(queue.put(mapped_batch),loop)
                fut.result()

    except Exception as e:
        exc = HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f'Snowflake Producer Error: {str(e)}'
        )
        # error Log
        log_coro = E_LOGGER.log(exc,error_code=status.HTTP_502_BAD_GATEWAY)
        future = asyncio.run_coroutine_threadsafe(log_coro,loop)
        try:
            future.result(timeout=5)
        except Exception:
            pass
        raise exc
    finally:
        try:
            asyncio.run_coroutine_threadsafe(queue.put(None),loop).result(timeout=5)
        except Exception:
            pass

async def _consumer_task(db: AsyncSession,model: Any,queue: asyncio.Queue)->int:
    total_processed = 0
    batch_count = 0
    
    while True:
        batch = await queue.get()
        if batch is None:
            queue.task_done()
            break
        
        try:
            # insert
            count = await _batch_upsert(db,model,batch)
            await db.commit() 
            
            total_processed+=count
            batch_count+=1
            
            if batch_count % 10 == 0:
                logger.info(f'[{model.__tablename__}] Sync progress: {total_processed} rows processed')
                
        except Exception as e:
            await db.rollback()
            exc = HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f'Consumer DB Error: {str(e)}'
            )
            await E_LOGGER.log(exc,error_code=status.HTTP_500_INTERNAL_SERVER_ERROR)
            raise e
        finally:
            queue.task_done()

    return total_processed

async def _pipeline_process(
    sf_engine: Engine,
    db: AsyncSession,
    sql: str,
    model: Any,
    chunk_size: int
)->int:
    """Producer consumer pipeline"""
    # queue 限制 5 個 batch
    queue = asyncio.Queue(maxsize=5)
    loop = asyncio.get_running_loop()
    
    # 使用 executor 執行同步 _producer_task
    producer_future = loop.run_in_executor(
        None,_producer_task,sf_engine,sql,queue,chunk_size,loop
    )
    
    consumer_future = asyncio.create_task(_consumer_task(db,model,queue))
    
    done,pending = await asyncio.wait(
        [producer_future,consumer_future],
        return_when=asyncio.FIRST_EXCEPTION
    )

    for task in done:
        if task.exception():
            if not consumer_future.done():
                consumer_future.cancel()
            raise task.exception()

    return await consumer_future

async def sync_company_data(sf_engine: Engine,db: AsyncSession)->dict:
    async with AsyncJobTracker('sync_company_profile',session=db):
        start_time = time.perf_counter()
        
        model = Company
        
        try:
            logger.info(f'Starting sync for {model.__tablename__}...')
            
            total_count = await _pipeline_process(
                sf_engine=sf_engine,
                db=db,
                sql=_CompanyConfig.SQL_ALL_COMPANIES,
                model=model,
                chunk_size=20000
            )

            elapsed = round(time.perf_counter()-start_time,3)
            return {
                'success': True,
                'message': 'Company data sync completed successfully',
                'elapsed_seconds': elapsed,
                'data': {'total_processed': total_count}
            }
            
        except Exception as e:
            logger.error(f'Sync failed: {e}')
            raise e
