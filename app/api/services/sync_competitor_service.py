from sqlalchemy import Engine,text,delete,select,func,literal
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Any,Dict,List,Set,Tuple
from datetime import datetime
import pytz,asyncio,logging,time

from app.utils.job_tracker import AsyncJobTracker
from app.utils.error_logger import ErrorLogger
from app.models.company_competitors import CompanyCompetitor

logger = logging.getLogger(__name__)
E_LOGGER = ErrorLogger(service_name='sync_competitor')

TW_TZ = pytz.timezone('Asia/Taipei')

class _Config:
    CHUNK_SIZE = 5000
    
    SQL_SNOWFLAKE = """
        SELECT 
            COMPETITORID AS "source_id",
            COMPANYID AS "company_id",
            COMPETITORCOMPANYID AS "competitor_id",
            MD5(CONCAT(
                IFNULL(TO_CHAR(COMPANYID), ''), '|',
                IFNULL(TO_CHAR(COMPETITORCOMPANYID), '')
            )) as "row_hash"
        FROM CIQCOMPETITORS
        ORDER BY COMPETITORID
    """
    
def _map_snowflake_row(row: Any)->Dict[str,Any]:
    try:
        return {
            'source_id': row['source_id'],
            'company_id': row['company_id'],
            'competitor_id': row['competitor_id'],
            'row_hash': row['row_hash']
        }
    except KeyError:
        # fallback
        return {
            'source_id': row['SOURCE_ID'],
            'company_id': row['COMPANY_ID'],
            'competitor_id': row['COMPETITOR_ID'],
            'row_hash': row['ROW_HASH']
        }
        
async def _load_existing_map(db: AsyncSession)->Dict[int,Dict]:
    stmt = select(
        CompanyCompetitor.id,
        CompanyCompetitor.source_id,
        func.md5(func.concat(
            func.ifnull(CompanyCompetitor.company_id,''), 
            literal('|'), 
            func.ifnull(CompanyCompetitor.competitor_id,'')
        )).label('row_hash')
    )
    
    result = await db.execute(stmt)
    rows = result.mappings().all()
    
    existing_map = {}
    for r in rows:
        if r['source_id']:
            existing_map[r['source_id']] = {
                'id': r['id'],
                'hash': r['row_hash']
            }
    
    return existing_map

async def _batch_write(db: AsyncSession,records: List[dict],is_update: bool):
    """Session.bulk_insert_mappings / bulk_update_mappings with commit"""
    if not records: return
    
    if is_update:
        await db.run_sync(lambda session: session.bulk_update_mappings(CompanyCompetitor,records))
    else:
        await db.run_sync(lambda session: session.bulk_insert_mappings(CompanyCompetitor,records))
    
    await db.commit()

async def _process_deletes(db: AsyncSession,existing_ids: Set[int],seen_ids: Set[int])->int:
    ids_to_delete = list(existing_ids-seen_ids)
    total_deleted = len(ids_to_delete)
    
    if not ids_to_delete: return 0
    
    logger.info(f'Found {total_deleted} obsolete records to delete')
    
    for i in range(0,total_deleted,_Config.CHUNK_SIZE):
        chunk = ids_to_delete[i:i+_Config.CHUNK_SIZE]
        stmt = delete(CompanyCompetitor).where(CompanyCompetitor.source_id.in_(chunk))
        await db.execute(stmt)
        await db.commit()
    
    return total_deleted

def _producer_task(sf_engine: Engine,queue: asyncio.Queue,loop: asyncio.AbstractEventLoop):
    """Producer: snowflake I/O thread executor"""
    try:
        with sf_engine.connect() as conn:
            result = conn.execute(
                text(_Config.SQL_SNOWFLAKE).execution_options(stream_results=True)
            )
            result_mapping = result.mappings()
            
            while True:
                rows = result_mapping.fetchmany(_Config.CHUNK_SIZE)
                if not rows: break
                
                batch_data = [_map_snowflake_row(row) for row in rows]
                
                fut = asyncio.run_coroutine_threadsafe(queue.put(batch_data),loop)
                fut.result()
    except Exception as e:
        logger.error(f'Producer failed: {e}')
        # 傳遞異常給 consumer，讓主流程知道 producer 失敗
        asyncio.run_coroutine_threadsafe(queue.put(e),loop).result()
    finally:
        asyncio.run_coroutine_threadsafe(queue.put(None),loop).result()

async def _consumer_task(db: AsyncSession,queue: asyncio.Queue,existing_map: Dict[int,Dict])->Tuple[int,int,int,Set[int]]:
    """Consumer: compare & write"""
    total_inserted = 0
    total_updated = 0
    total_skipped = 0
    insert_buffer = []
    update_buffer = []
    seen_snowflake_ids = set()
    producer_error = None
    
    while True:
        batch = await queue.get()
        
        # producer 發生錯誤
        if isinstance(batch,Exception):
            producer_error = batch
            queue.task_done()
            continue
        
        if batch is None:
            queue.task_done()
            break
        
        for row in batch:
            source_id = row['source_id']
            new_hash = row['row_hash']
            
            seen_snowflake_ids.add(source_id)
            
            if source_id in existing_map:
                existing = existing_map[source_id]
                if existing['hash'] != new_hash:
                    update_buffer.append({
                        'id': existing['id'],
                        'source_id': source_id,
                        'company_id': row['company_id'],
                        'competitor_id': row['competitor_id'],
                        'updated_at': datetime.now(TW_TZ) 
                    })
                else:
                    total_skipped+=1
            else:
                insert_buffer.append({
                    'source_id': source_id,
                    'company_id': row['company_id'],
                    'competitor_id': row['competitor_id'],
                    'created_at': datetime.now(TW_TZ),
                    'updated_at': datetime.now(TW_TZ)
                })
        
        if len(insert_buffer) >= _Config.CHUNK_SIZE:
            await _batch_write(db,insert_buffer,is_update=False)
            total_inserted+=len(insert_buffer)
            insert_buffer = []
            
        if len(update_buffer) >= _Config.CHUNK_SIZE:
            await _batch_write(db,update_buffer,is_update=True)
            total_updated+=len(update_buffer)
            update_buffer = []
        
        queue.task_done()
    
    # flush remaining buffers
    if insert_buffer:
        await _batch_write(db,insert_buffer,is_update=False)
        total_inserted+=len(insert_buffer)
    
    if update_buffer:
        await _batch_write(db,update_buffer,is_update=True)
        total_updated+=len(update_buffer)
    
    # 如果 producer 發生錯誤，拋出異常中斷主流程
    if producer_error:
        raise RuntimeError(f'Producer failed during sync: {producer_error}') from producer_error
    
    return total_inserted,total_updated,total_skipped,seen_snowflake_ids

async def sync_competitor(sf_engine: Engine,db: AsyncSession)->dict:
    async with AsyncJobTracker('sync_company_competitors',session=db):
        start_time = time.perf_counter()
        
        # load existing
        existing_map = await _load_existing_map(db)
        
        queue = asyncio.Queue(maxsize=5)
        loop = asyncio.get_running_loop()
        
        producer_fut = loop.run_in_executor(None,_producer_task,sf_engine,queue,loop)
        consumer_task = asyncio.create_task(_consumer_task(db,queue,existing_map))
        
        await producer_fut
        ins,upd,skip,seen_ids = await consumer_task
        
        deleted = await _process_deletes(db,set(existing_map.keys()),seen_ids)
        
        elapsed = round(time.perf_counter()-start_time,3)
        return {
            'success': True,
            'message': f'Sync Done. Ins: {ins}, Upd: {upd}, Skip: {skip}, Del: {deleted}',
            'elapsed_seconds': elapsed
        }
