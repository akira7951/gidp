from fastapi import HTTPException,status
from sqlalchemy import Engine,case,text,update,select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.dialects.mysql import insert as mysql_insert
from typing import Any,Dict,List
import time,hashlib,logging,asyncio

from app.utils.job_tracker import AsyncJobTracker
from app.utils.error_logger import ErrorLogger
from app.models.business_description import BusinessDescription
from app.models.business_description_long import BusinessDescriptionLong
from app.models.business_description_translate import BusinessDescriptionTranslate

logger = logging.getLogger(__name__)
E_LOGGER = ErrorLogger(service_name='sync_description')

class _DescriptionConfig:
    SQL_CIQ_DESC_SHORT = 'SELECT COMPANYID AS "COMPANYID", BUSINESSDESCRIPTION AS "BUSINESSDESCRIPTION" FROM CIQBUSINESSDESCRIPTION'
    SQL_CIQ_DESC_LONG = 'SELECT COMPANYID AS "COMPANYID", LONGBUSINESSDESCRIPTION AS "LONGBUSINESSDESCRIPTION" FROM CIQBUSINESSDESCRIPTIONLONG'

def _md5_str(text: str)->str:
    """計算 MD5處理 none 的情況"""
    if not text:
        return 'd41d8cd98f00b204e9800998ecf8427e' # MD5('')
    return hashlib.md5(text.encode('utf-8')).hexdigest()

def _map_row(row: Any,is_long: bool)->Dict[str,Any]:
    target_key = 'LONGBUSINESSDESCRIPTION' if is_long else 'BUSINESSDESCRIPTION'

    try:
        desc = row[target_key]
    except KeyError:
        desc = row.get(target_key.lower())
    
    desc = desc or ''
    
    try:
        cid = row['COMPANYID']
    except KeyError:
        cid = row['companyid']
        
    return {
        'company_id': cid,
        'description': desc,
        'description_md5': _md5_str(desc)
    }

def _producer_task(
    sf_engine: Engine,
    sql: str,
    is_long: bool,
    queue: asyncio.Queue,
    chunk_size: int,
    loop: asyncio.AbstractEventLoop
):
    """
    Producer: fetch from snowflake -> calculate md5 -> put into queue
    
    Running in a separate thread
    """
    try:
        with sf_engine.connect() as conn:
            # stream_results=True use server side cursor
            result = conn.execute(text(sql).execution_options(stream_results=True))
            result_mapping = result.mappings()
            
            while True:
                rows = result_mapping.fetchmany(chunk_size)
                if not rows:
                    break
                
                batch_data = [_map_row(row,is_long) for row in rows]
                
                # 將資料放入 queue (thread-safe put)
                fut = asyncio.run_coroutine_threadsafe(queue.put(batch_data),loop)
                fut.result() # wait for put to complete
    except Exception as e:
        logger.error(f'Producer Error: {e}')
        exc = HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f'Producer error (is_long={is_long}): {str(e)}'
        )
        # log error via async logger
        log_coro = E_LOGGER.log(exc,error_code=status.HTTP_502_BAD_GATEWAY)
        try:
            asyncio.run_coroutine_threadsafe(log_coro,loop).result(timeout=5)
        except Exception:
            pass
    finally:
        asyncio.run_coroutine_threadsafe(queue.put(None),loop).result()

async def _batch_upsert(db: AsyncSession,model: Any,records: List[dict])->int:
    """Insert on duplicate key update and reset translation status if description changed"""
    
    if not records: return 0
    
    table = model.__table__ if hasattr(model, '__table__') else model
    
    stmt = mysql_insert(table).values(records)
    
    # Logic:
    # 1. 如果 key 衝突 (company_id 已存在) -> 更新 description 和 md5
    # 2. 如果 md5 變了 -> 清空 description_zh 和 last_translated_at
    # 3. 如果 md5 沒變 -> 保持 description_zh 和 last_translated_at 原樣
    upsert_stmt = stmt.on_duplicate_key_update(
        description=stmt.inserted.description,
        description_md5=stmt.inserted.description_md5,
        description_zh=case(
            (table.c.description_md5 != stmt.inserted.description_md5,None),
            else_=table.c.description_zh
        ),
        last_translated_at=case(
            (table.c.description_md5 != stmt.inserted.description_md5,None),
            else_=table.c.last_translated_at
        )
    )
    
    try:
        await db.execute(upsert_stmt)
        
        batch_cids = [r['company_id'] for r in records]
        
        reset_stmt = (
            update(BusinessDescriptionTranslate)
            .where(
                BusinessDescriptionTranslate.cid.in_(batch_cids),
                BusinessDescriptionTranslate.is_modified==1
            )
            .where(
                select(table.c.description_zh)
                .where(table.c.company_id==BusinessDescriptionTranslate.cid)
                .scalar_subquery()
                .is_(None)
            )
            .values(is_modified=0)
        )
        
        await db.execute(reset_stmt)
        await db.commit()
        return len(records)
    except SQLAlchemyError as e:
        logger.error(f'Batch upsert failed for {model.__tablename__}: {e}')
        await db.rollback()
        return 0

async def _consumer_task(db: AsyncSession,model: Any,queue: asyncio.Queue)->int:
    """從 queue 拿資料導入 mysql"""
    total_processed_rows = 0
    batch_count = 0
    
    while True:
        batch = await queue.get()
        if batch is None:
            queue.task_done()
            break
        
        row_count = await _batch_upsert(db,model,batch)
        total_processed_rows+=row_count
        batch_count+=1
        
        queue.task_done()
        
        if batch_count % 50 == 0:
            logger.info(f'[{model.__tablename__}] Processed batch {batch_count}. Rows: {total_processed_rows}...')
    
    return total_processed_rows

async def _pipeline(
    sf_engine: Engine,
    db: AsyncSession,
    sql: str,
    target_model: Any,
    is_long: bool,
    chunk_size: int
):
    """Create & run producer consumer pipeline"""
    queue = asyncio.Queue(maxsize=5) # 緩衝區設為 5 個 batch 防止記憶體爆掉
    loop = asyncio.get_running_loop()
    
    # start producer: in thread executor
    producer_fut = loop.run_in_executor(
        None, _producer_task,sf_engine,sql,is_long,queue,chunk_size,loop
    )
    
    # start consumer (async task)
    consumer_result = await _consumer_task(db,target_model,queue)
    
    # 確保 producer 正常結束
    await producer_fut
    
    return consumer_result

async def sync_description(sf_engine: Engine,db: AsyncSession,chunk_size: int=5000)->dict:
    async with AsyncJobTracker('sync_company_description',session=db):
        start_time = time.perf_counter()
        logger.info('Starting Business Description Sync...')
        
        # sync short description
        logger.info('Syncing Short Descriptions...')
        short_rowcount = await _pipeline(
            sf_engine,db,_DescriptionConfig.SQL_CIQ_DESC_SHORT,BusinessDescription,is_long=False,chunk_size=chunk_size
        )
        
        # sync long description
        logger.info('Syncing Long Descriptions...')
        long_rowcount = await _pipeline(
            sf_engine,db,_DescriptionConfig.SQL_CIQ_DESC_LONG,BusinessDescriptionLong,is_long=True,chunk_size=chunk_size
        )
        
        elapsed = round(time.perf_counter()-start_time,3)
        total_process = short_rowcount+long_rowcount
        logger.info(f'Sync Completed in {elapsed}s. Total processed: {total_process}')
        
        return {
            'success': True,
            'message': 'Business description sync completed',
            'elapsed_seconds': elapsed,
            'data': {
                'short_desc_rowcount_metric': short_rowcount,
                'long_desc_rowcount_metric': long_rowcount,
                'total_processed': total_process
            }
        }
