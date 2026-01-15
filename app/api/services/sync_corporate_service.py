from fastapi import HTTPException, status
from sqlalchemy import text, Engine
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.dialects.mysql import insert as mysql_insert
from typing import Any,Dict,List,Optional
from datetime import datetime,timedelta,timezone
import time,logging,asyncio

from app.utils.time import TimeService
from app.utils.job_tracker import AsyncJobTracker
from app.utils.error_logger import ErrorLogger
from app.models.corporate_events import CorporateEvents as CorporateEventModel
from app.models.corporate_future_events import CorporateFutureEvents as CorporateFutureEventModel

logger = logging.getLogger(__name__)
E_LOGGER = ErrorLogger(service_name='sync_corporate')

TAIPEI_TZ = timezone(timedelta(hours=8))

class _CorporateConfig:
    SQL_CIQKEYDEV = """
        SELECT
            b.objectid AS companyid,
            a.keydevid AS keydevid,
            a.headline AS headline,
            a.situation AS situation,
            a.announceddatetimezoneid AS announceddatetimezoneid,
            a.announceddate AS announceddate,
            a.announceddateutc AS announceddateutc,
            a.entereddateutc AS entereddateutc,
            a.lastmodifieddateutc AS lastmodifieddateutc,
            a.mostimportantdateutc AS mostimportantdateutc,
            c.keydeveventtypename AS keydeveventtypename
        FROM ciqKeyDev AS a
        JOIN CIQKEYDEVToObjectToEventType AS b ON a.keydevid = b.keydevid
        JOIN ciqKeyDevCategoryType AS c ON b.keyDevEventTypeID = c.keyDevEventTypeId
        WHERE a.sptodate IS NULL
          AND b.sptodate IS NULL
          AND a.entereddateutc >= :start_at 
          AND a.entereddateutc < :end_at
        ORDER BY mostimportantdateutc DESC
    """

    SQL_CIQEVENT_PIT = """
        SELECT
            b.objectid AS companyid,
            a.keydevid AS keydevid,
            a.headline AS headline,
            a.situation AS situation,
            a.announceddatetimezoneid AS announceddatetimezoneid,
            a.announceddate AS announceddate,
            a.announceddateutc AS announceddateutc,
            a.entereddateutc AS entereddateutc,
            a.lastmodifieddateutc AS lastmodifieddateutc,
            a.mostimportantdateutc AS mostimportantdateutc,
            c.keydeveventtypename AS keydeveventtypename
        FROM ciqEventPIT a
        JOIN ciqeventtoobjecttoeventtypePIT b ON a.keydevid = b.keydevid
        JOIN ciqEventType c ON b.keyDevEventTypeId = c.keyDevEventTypeId
        WHERE a.sptodate IS NULL
          AND b.sptodate IS NULL
          AND a.entereddateutc >= :start_at 
          AND a.entereddateutc < :end_at
        ORDER BY mostimportantdateutc DESC
    """

def _map_row(row: Any)->Dict[str,Any]:
    ingested_at_taipei = datetime.now(TAIPEI_TZ).replace(tzinfo=None)
    return {
        'company_id': row['companyid'],
        'event_uid': row['keydevid'],
        'headline': row['headline'],
        'summary': row['situation'],
        'tz_id': row['announceddatetimezoneid'],
        'announce_at': row['announceddate'],
        'announce_at_utc': row['announceddateutc'],
        'created_at_utc': row['entereddateutc'],
        'updated_at_utc': row['lastmodifieddateutc'],
        'event_at_utc': row['mostimportantdateutc'],
        'event_type': row['keydeveventtypename'],
        'ingested_at': ingested_at_taipei
    }

def _producer_task(
    sf_engine: Engine,
    sql: str,
    params: dict,
    queue: asyncio.Queue,
    chunk_size: int,
    loop: asyncio.AbstractEventLoop
):
    try:
        with sf_engine.connect() as conn:
            # stream_results=True 避免 OOM
            result = conn.execute(text(sql).execution_options(stream_results=True),params)
            result_mapping = result.mappings()
            
            while True:
                rows = result_mapping.fetchmany(chunk_size)
                if not rows:
                    break
                
                batch_data = [_map_row(row) for row in rows]
                
                fut = asyncio.run_coroutine_threadsafe(queue.put(batch_data),loop)
                fut.result() 
                
    except Exception as e:
        logger.error(f'Producer Error: {e}')
        exc = HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f'Producer error: {str(e)}'
        )
        log_coro = E_LOGGER.log(exc,error_code=status.HTTP_502_BAD_GATEWAY)
        try:
            asyncio.run_coroutine_threadsafe(log_coro,loop).result(timeout=5)
        except Exception:
            pass
    finally:
        asyncio.run_coroutine_threadsafe(queue.put(None),loop).result()

async def _batch_upsert(db: AsyncSession,model: Any,records: List[dict])->int:
    if not records: return 0
    
    table = model.__table__ if hasattr(model,'__table__') else model
    
    try:
        stmt = mysql_insert(table).values(records)
        ins = getattr(stmt,'excluded',getattr(stmt,'inserted',None))
        if ins is None:
            raise SQLAlchemyError('SQLAlchemy version incompatible')

        update_dict = {}
        for col in table.columns:
            if col.name not in ['id','created_at_utc']:
                update_dict[col.name] = getattr(ins,col.name)
        
        upsert_stmt = stmt.on_duplicate_key_update(update_dict)
        
        await db.execute(upsert_stmt)
        await db.commit()
        return len(records)
        
    except SQLAlchemyError as e:
        logger.error(f'Batch upsert failed for {model.__tablename__}: {e}')
        await db.rollback()
        return 0

async def _consumer_task(db: AsyncSession,model: Any,queue: asyncio.Queue)->int:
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
    
    return total_processed_rows

async def _pipeline(sf_engine,db,sql,params,target_model,chunk_size)->int:
    queue = asyncio.Queue(maxsize=5)
    loop = asyncio.get_running_loop()
    
    producer_fut = loop.run_in_executor(None,_producer_task,sf_engine,sql,params,queue,chunk_size,loop)
    consumer_result = await _consumer_task(db,target_model,queue)
    
    await producer_fut
    
    return consumer_result

async def sync_corporate_events(
    sf_engine: Engine,
    db: AsyncSession,
    start_at: Optional[datetime] = None,
    end_at: Optional[datetime] = None,
    chunk_size: int = 5000
)->dict:
    async with AsyncJobTracker('sync_corporate_events',session=db):
        start_time = time.perf_counter()
        
        if not start_at or not end_at:
            now_taipei = datetime.now(TAIPEI_TZ)
            end_at_taipei = now_taipei.replace(hour=0,minute=0,second=0,microsecond=0)
            start_at_taipei = end_at_taipei - timedelta(days=1)
        else:
            start_at_taipei = start_at if start_at.tzinfo else start_at.replace(tzinfo=TAIPEI_TZ)
            end_at_taipei = end_at if end_at.tzinfo else end_at.replace(tzinfo=TAIPEI_TZ)

        start_at_utc = start_at_taipei.astimezone(timezone.utc).replace(tzinfo=None)
        end_at_utc = end_at_taipei.astimezone(timezone.utc).replace(tzinfo=None)

        params = {'start_at': start_at_utc,'end_at': end_at_utc}
        
        logger.info(f'Starting Corporate Event Sync (Strict Match Mode)...')
        logger.info(f'Query Range (UTC): {start_at_utc} ~ {end_at_utc}')

        # pipeline: current events
        current_rows = await _pipeline(sf_engine,db,_CorporateConfig.SQL_CIQKEYDEV,params,CorporateEventModel,chunk_size)
        
        # pipeline: future events
        future_rows = await _pipeline(sf_engine,db,_CorporateConfig.SQL_CIQEVENT_PIT,params,CorporateFutureEventModel,chunk_size)
        
        elapsed = round(time.perf_counter()-start_time,3)
        total_processed = current_rows+future_rows
        
        logger.info(f'Sync Completed. Total: {total_processed}')
        
        return {
            'success': True,
            'message': 'Corporate event strict sync completed',
            'elapsed_seconds': elapsed,
            'data': {
                'query_range_utc': f'{start_at_utc} ~ {end_at_utc}',
                'current_inserted': current_rows, 
                'future_inserted': future_rows,
                'total_processed': total_processed
            }
        }
