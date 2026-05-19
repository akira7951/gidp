from sqlalchemy import Engine,text
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Any,Dict,List,Tuple
from datetime import datetime
import time,logging,asyncio,pytz,gc

from app.models.company_products import CompanyProduct
from app.utils.job_tracker import AsyncJobTracker
from app.utils.system_monitor import SystemMonitor

logger = logging.getLogger(__name__)

class _Config:
    CHUNK_SIZE = 1500 
    BATCH_SIZE = 1500
    SF_TIMEOUT_SECONDS = 600
    TW_TZ = pytz.timezone('Asia/Taipei')
    
    SQL_SNOWFLAKE = """
        SELECT 
            COMPANYID AS "company_id",
            PRODUCTID AS "product_id",
            PRODUCTNAME AS "product_name",
            PRODUCTDESCRIPTION AS "product_desp",
            CURRENTFLAG AS "current_flag",
            MD5(CONCAT(
                IFNULL(PRODUCTNAME, ''), '|',
                IFNULL(PRODUCTDESCRIPTION, ''), '|',
                IFNULL(TO_CHAR(CURRENTFLAG), '')
            )) as "row_hash"
        FROM CIQPRODUCT
    """
    
    SQL_MYSQL_EXISTING = """
        SELECT 
            id, 
            company_id, 
            product_id,
            MD5(CONCAT(
                IFNULL(product_name, ''), '|',
                IFNULL(product_desp, ''), '|',
                IFNULL(current_flag, '')
            )) as row_hash
        FROM company_products
    """

def _map_snowflake_row(row: Any)->Dict[str,Any]:
    try:
        return {
            'company_id': row['company_id'],
            'product_id': row['product_id'],
            'product_name': row['product_name'],
            'product_desp': row['product_desp'],
            'current_flag': row['current_flag'],
            'row_hash': row['row_hash']
        }
    except KeyError:
        return {
            'company_id': row['COMPANY_ID'],
            'product_id': row['PRODUCT_ID'],
            'product_name': row['PRODUCT_NAME'],
            'product_desp': row['PRODUCT_DESP'],
            'current_flag': row['CURRENT_FLAG'],
            'row_hash': row.get('ROW_HASH',row.get('row_hash'))
        }

async def _batch_write_fast(db: AsyncSession,model: Any,records: List[dict],is_update: bool):
    """sqlalchemy core bulk oprations"""
    if not records: return
    try:
        if is_update:
            await db.run_sync(lambda session: session.bulk_update_mappings(model, records))
        else:
            await db.run_sync(lambda session: session.bulk_insert_mappings(model, records))
        await db.commit()
        
        db.expunge_all()
    except Exception as e:
        await db.rollback()
        logger.error(f'Batch write failed: {e}')
        raise e

async def _batch_delete_fast(db: AsyncSession,model: Any,ids: List[int]):
    if not ids: return
    try:
        from sqlalchemy import delete
        stmt = delete(model).where(model.id.in_(ids))
        await db.execute(stmt)
        await db.commit()
    except Exception as e:
        await db.rollback()
        logger.error(f'Batch delete failed: {e}')
        raise e

def _producer_task(sf_engine: Engine,queue: asyncio.Queue,loop: asyncio.AbstractEventLoop):
    try:
        with sf_engine.connect() as conn:
            # stream_results=True 避免 OOM
            result = conn.execute(
                text(_Config.SQL_SNOWFLAKE).execution_options(
                    stream_results=True,
                    timeout=_Config.SF_TIMEOUT_SECONDS
                )
            )
            result_mapping = result.mappings()
            
            while True:
                rows = result_mapping.fetchmany(_Config.CHUNK_SIZE)
                if not rows:
                    break
                
                batch_data = [_map_snowflake_row(row) for row in rows]
                fut = asyncio.run_coroutine_threadsafe(queue.put(batch_data),loop)
                fut.result()
                
                del rows
                del batch_data
    except Exception as e:
        logger.error(f'Producer failed: {e}')
        asyncio.run_coroutine_threadsafe(queue.put(e),loop).result()
    finally:
        asyncio.run_coroutine_threadsafe(queue.put(None),loop).result()

async def _consumer_task(db: AsyncSession,queue: asyncio.Queue,existing_map: Dict[Tuple,Dict])->Dict[str,int]:
    stats = {
        'inserted': 0,'updated': 0,'skipped': 0,'duplicates': 0,'total_processed': 0
    }
    
    insert_buffer = []
    update_buffer = []
    seen_keys_in_run = set()
    
    while True:
        batch = await queue.get()
        
        if isinstance(batch,Exception):
            queue.task_done()
            raise batch
        
        if batch is None:
            queue.task_done()
            break
        
        for row in batch:
            stats['total_processed']+=1
            key = (row['company_id'], row['product_id'])
            
            # Run-time Deduplication
            if key in seen_keys_in_run:
                stats['duplicates']+=1
                continue
            seen_keys_in_run.add(key)
            
            new_hash = row['row_hash']
            
            if key in existing_map:
                existing = existing_map[key]
                if existing['hash'] != new_hash:
                    update_buffer.append({
                        'id': existing['id'],
                        'company_id': row['company_id'],
                        'product_id': row['product_id'],
                        'product_name': row['product_name'],
                        'product_desp': row['product_desp'],
                        'current_flag': row['current_flag'],
                        'updated_at': datetime.now(_Config.TW_TZ)
                    })
                else:
                    stats['skipped']+=1
            else:
                insert_buffer.append({
                    'company_id': row['company_id'],
                    'product_id': row['product_id'],
                    'product_name': row['product_name'],
                    'product_desp': row['product_desp'],
                    'current_flag': row['current_flag'],
                    'created_at': datetime.now(_Config.TW_TZ),
                    'updated_at': datetime.now(_Config.TW_TZ)
                })
        
        # 寫入 Buffer
        if len(insert_buffer) >= _Config.BATCH_SIZE:
            await _batch_write_fast(db,CompanyProduct,insert_buffer,is_update=False)
            stats['inserted']+=len(insert_buffer)
            insert_buffer.clear()
            
        if len(update_buffer) >= _Config.BATCH_SIZE:
            await _batch_write_fast(db,CompanyProduct,update_buffer,is_update=True)
            stats['updated']+=len(update_buffer)
            update_buffer.clear()
            
        queue.task_done()
    
        del batch
        if stats['total_processed'] % (_Config.BATCH_SIZE*5) == 0:
            gc.collect()
    
    # 清空剩餘 Buffer
    if insert_buffer:
        await _batch_write_fast(db,CompanyProduct,insert_buffer,is_update=False)
        stats['inserted']+=len(insert_buffer)
    if update_buffer:
        await _batch_write_fast(db,CompanyProduct,update_buffer,is_update=True)
        stats['updated']+=len(update_buffer)
    
    return stats,seen_keys_in_run

async def sync_product(sf_engine: Engine,db: AsyncSession):
    async with AsyncJobTracker('sync_company_products',session=db):
        start_time = time.perf_counter()
        
        SystemMonitor.check_memory_safety(threshold_percent=85)
        
        existing_map = {}
        stmt = text(_Config.SQL_MYSQL_EXISTING).execution_options(yield_per=5000)
        result = await db.stream(stmt)
        
        async for partition in result.partitions():
            for row in partition:
                # 透過 ._mapping 將 Row 物件安全轉換為字典格式
                mapping = row._mapping
                existing_map[(mapping['company_id'],mapping['product_id'])] = {
                    'id': mapping['id'],
                    'hash': mapping['row_hash']
                }

        gc.collect()
        
        queue = asyncio.Queue(maxsize=3) # 緩衝 10 個 chunks
        loop = asyncio.get_running_loop()
        
        # producer thread
        producer_fut = loop.run_in_executor(None,_producer_task,sf_engine,queue,loop)
        
        # consumer
        consumer_task = asyncio.create_task(_consumer_task(db,queue,existing_map))
        
        try:
            stats,seen_keys = await consumer_task
            await producer_fut
        except Exception as e:
            if not consumer_task.done():
                consumer_task.cancel()
            raise e
        
        all_existing_keys = set(existing_map.keys())
        keys_to_delete = list(all_existing_keys-seen_keys)
        
        total_deleted = len(keys_to_delete)
        if keys_to_delete:
            ids_to_delete = [existing_map[k]['id'] for k in keys_to_delete]
            for i in range(0,len(ids_to_delete),_Config.BATCH_SIZE):
                batch_ids = ids_to_delete[i:i+_Config.BATCH_SIZE]
                await _batch_delete_fast(db,CompanyProduct,batch_ids)
        
        # verify
        sf_total = stats['total_processed']
        valid_unique = len(seen_keys)
        duplicates = stats['duplicates']
        
        msg = (f"SF Rows: {sf_total} (Unique: {valid_unique}, Dups: {duplicates}). "
               f"Ins: {stats['inserted']}, Upd: {stats['updated']}, "
               f"Del: {total_deleted}, Skip: {stats['skipped']}")
        
        elapsed = round(time.perf_counter()-start_time,3)
        
        del existing_map
        del seen_keys
        gc.collect()
        
        return {
            'success': True,
            'message': msg,
            'elapsed_seconds' : elapsed
        }
