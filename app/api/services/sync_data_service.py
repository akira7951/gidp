from fastapi import HTTPException,status
from sqlalchemy import Engine,select,update,insert,text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.mysql import insert as mysql_insert
from typing import Dict,Type
from datetime import datetime
from zoneinfo import ZoneInfo
import time,json,os

from app.core.config import TIME_ZONE
from app.utils.error_logger import ErrorLogger
from app.utils.job_tracker import AsyncJobTracker

from app.models.country import Country
from app.models.exchange import Exchange
from app.models.tickers import Tickers
from app.models.simple_industry import SimpleIndustry
from app.models.company_status import CompanyStatus
from app.models.company_type import CompanyType

from app.models.ciq_country_geo import CIQCountrGEO
from app.models.ciq_simple_industry import CIQSimpleIndustry
from app.models.ciq_company_status import CIQCompanyStatus
from app.models.ciq_company_type import CIQCompanyType

E_LOGGER = ErrorLogger(service_name='market_data')

TW_TZ = ZoneInfo(TIME_ZONE)

SF_FETCH_SIZE = 50000
MYSQL_BATCH_SIZE = 5000

async def country_data(sf_engine: Engine,db: AsyncSession):
    async with AsyncJobTracker('sync_master_country',session=db):
        start_time = time.perf_counter()

        sf_rows = []
        with sf_engine.connect() as conn:
            stmt = select(CIQCountrGEO).order_by(CIQCountrGEO.COUNTRYID)
            result = conn.execute(stmt).mappings().all()
            sf_rows = list(result)

        if not sf_rows:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='No data in Snowflake'
            )

        BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        COUNTRY_MAP_PATH = os.path.join(BASE_DIR,'data','country_map.json')

        with open(COUNTRY_MAP_PATH,encoding='utf-8') as f:
            COUNTRY_MAP = json.load(f)

        for row in sf_rows:
            iso_code = row['ISOCOUNTRY3']
            country_name = row['COUNTRY']
            country_id = row['COUNTRYID']
            region_id = row['REGIONID']
            region_name = row['REGION']

            name_zh = COUNTRY_MAP.get(iso_code,{}).get('zh',country_name)

            q = await db.execute(select(Country).where(Country.iso_alpha3==iso_code))
            existing = q.scalar_one_or_none()

            if existing:
                # upd
                await db.execute(
                    update(Country)
                    .where(Country.iso_alpha3==iso_code)
                    .values(
                        country_id=country_id,
                        name_en=country_name,
                        name_zh=name_zh,
                        region_id=region_id,
                        region=region_name
                    )
                )
            else:
                # insert
                await db.execute(
                    insert(Country).values(
                        country_id=country_id,
                        iso_alpha3=iso_code,
                        name_en=country_name,
                        name_zh=name_zh,
                        region_id=region_id,
                        region=region_name
                    )
                )

        await db.commit()

        return {
            'success': True,
            'message': 'Sync completed',
            'elapsed_seconds': round(time.perf_counter()-start_time,3)
        }

async def simple_industry(sf_engine: Engine,db: AsyncSession):
    async with AsyncJobTracker('sync_master_industry',session=db):
        start_time = time.perf_counter()
        total_added = total_updated = 0

        sf_rows = []
        with sf_engine.connect() as conn:
            stmt = (
                select(CIQSimpleIndustry.SIMPLEINDUSTRYID,CIQSimpleIndustry.SIMPLEINDUSTRYDESCRIPTION)
                .order_by(CIQSimpleIndustry.SIMPLEINDUSTRYID.asc())
            )
            result = conn.execute(stmt).mappings().all()
            sf_rows = list(result)

        stmt_local = select(SimpleIndustry)
        result_local = await db.execute(stmt_local)
        local_rows = result_local.scalars().all()
        local_dict = {row.ind_id: row for row in local_rows}

        new_objs = []
        for row in sf_rows:
            ind_id = row['SIMPLEINDUSTRYID']
            ind_desc = row['SIMPLEINDUSTRYDESCRIPTION']

            local = local_dict.get(ind_id)
            if local:
                if local.ind_desc != ind_desc:
                    local.ind_desc = ind_desc
                    total_updated+=1
            else:
                new_objs.append(SimpleIndustry(
                    ind_id=ind_id,
                    ind_desc=ind_desc
                ))
                total_added+=1

        if new_objs:
            db.add_all(new_objs)

        await db.commit()

        return {
            'success': True,
            'message': f'SimpleIndustry sync completed: {total_added} added, {total_updated} updated',
            'elapsed_seconds': round(time.perf_counter()-start_time,3)
        }

async def exchange_info(sf_engine: Engine,db: AsyncSession):
    async with AsyncJobTracker('sync_master_exchange',session=db):
        start_time = time.perf_counter()

        query = text("""
            SELECT DISTINCT 
                e.EXCHANGEID AS exchange_id,
                e.EXCHANGENAME AS exchange_name,
                e.EXCHANGESYMBOL AS symbol,
                c.ISOCOUNTRY3 AS iso_alpha3,
                cy.ISOCODE AS currency
            FROM CIQEXCHANGE e
            LEFT JOIN CIQCOUNTRYGEO c ON e.COUNTRYID = c.COUNTRYID
            LEFT JOIN CIQCURRENCY cy ON e.CURRENCYID = cy.CURRENCYID
            WHERE 
                e.IMPORTANCELEVEL IS NOT NULL 
                AND e.EXCHANGESYMBOL IS NOT NULL
                AND LENGTH(TRIM(e.EXCHANGESYMBOL)) > 0
                AND LENGTH(TRIM(cy.CURRENCYID)) > 0
        """)

        sf_rows = []
        with sf_engine.connect() as conn:
            result = conn.execute(query).mappings().all()
            sf_rows = list(result)

        if not sf_rows:
            exc = HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='No data returned from Snowflake'
            )
            await E_LOGGER.log(exc,error_code=status.HTTP_404_NOT_FOUND)
            raise exc

        exchange_ids = [r['exchange_id'] for r in sf_rows]
        existing_objs = (
            await db.execute(
                select(Exchange).where(Exchange.exchange_id.in_(exchange_ids))
            )
        ).scalars().all()

        existing_map = {obj.exchange_id: obj for obj in existing_objs}

        for row in sf_rows:
            exchange_id = row['exchange_id']
            name = row['exchange_name']
            symbol = row['symbol']
            iso3 = row['iso_alpha3']
            currency = row['currency']

            if exchange_id in existing_map:
                # upd
                obj = existing_map[exchange_id]
                obj.exchange_name = name
                obj.symbol = symbol
                obj.iso_alpha3 = iso3
                obj.currency = currency
            else:
                # insert
                db.add(
                    Exchange(
                        exchange_id=exchange_id,
                        exchange_name=name,
                        symbol=symbol,
                        iso_alpha3=iso3,
                        currency=currency
                    )
                )

        await db.commit()

        return {
            'success': True,
            'message': 'Sync completed',
            'elapsed_seconds': round(time.perf_counter()-start_time, 3)
        }

async def _batch_execute(db: AsyncSession,rows: list[dict],is_update: bool=False):
    """ 通用批次執行 """
    if not rows: return
    try:
        if is_update:
            # update 會依賴 id
            await db.execute(update(Tickers),rows)
        else:
            stmt = mysql_insert(Tickers).values(rows)
            await db.execute(stmt)
        await db.commit()
    except Exception as e:
        await db.rollback()
        op = 'Update' if is_update else 'Insert'
        print(f"Batch {op} failed: {e}")
        raise e
    
async def sync_tickers(sf_engine: Engine,db: AsyncSession):
    async with AsyncJobTracker('sync_master_tickers',session=db):
        start_time = time.perf_counter()

        stmt = text("""
            SELECT 
                id, 
                trading_item_id, 
                company_id,
                ticker_symbol,
                exchange_symbol,
                MD5(CONCAT(
                    IFNULL(company_id, ''), '|',
                    IFNULL(ticker_symbol, ''), '|',
                    IFNULL(exchange_symbol, ''), '|',
                    IFNULL(country_id, '')
                )) as row_hash
            FROM tickers
        """)

        result = await db.execute(stmt)
        local_rows = result.mappings().all()

        existing_map_by_id = {}

        existing_keys = set()

        for r in local_rows:
            if r['trading_item_id']:
                existing_map_by_id[r['trading_item_id']] = {
                    'id': r['id'],
                    'hash': r['row_hash']
                }

            # 記錄已存在組合 Company + Ticker + Exchange
            key = (r['company_id'],r['ticker_symbol'],r['exchange_symbol'])
            existing_keys.add(key)

        query = text("""
            SELECT DISTINCT 
                t.tradingitemid AS trading_item_id,
                c.companyid AS company_id,
                t.tickersymbol AS ticker_symbol,
                x.exchangesymbol AS exchange_symbol,
                g.countryid AS country_id,
                MD5(CONCAT(
                    IFNULL(TO_CHAR(c.companyid), ''), '|',
                    IFNULL(t.tickersymbol, ''), '|',
                    IFNULL(x.exchangesymbol, ''), '|',
                    IFNULL(TO_CHAR(g.countryid), '')
                )) as row_hash
            FROM ciqcompany c
            JOIN ciqsecurity s ON c.companyid = s.companyid
            JOIN ciqtradingitem t ON s.securityid = t.securityid
            JOIN ciqexchange x ON x.exchangeid = t.exchangeid
            JOIN ciqcountrygeo g ON g.countryid = x.countryid
            WHERE 1=1 
            AND s.securitysubtypeid IN (1,2,3,37)
            AND t.tradingitemstatusid IN (15)    
        """)

        total_inserted = 0
        total_updated = 0
        total_skipped = 0

        insert_buffer = []
        update_buffer = []

        processed_business_keys_in_this_run = set()
        sf_trading_item_ids = set()

        with sf_engine.connect() as conn:
            result_proxy = conn.execution_options(stream_results=True).execute(query)

            while True:
                batch_rows = result_proxy.mappings().fetchmany(SF_FETCH_SIZE)
                if not batch_rows:
                    break
                
                for row in batch_rows:
                    source_id = row['trading_item_id']
                    sf_trading_item_ids.add(source_id)

                    # create business unique key
                    business_key = (row['company_id'],row['ticker_symbol'],row['exchange_symbol'])

                    # Business Key Level Deduplication
                    if business_key in processed_business_keys_in_this_run:
                        continue
                    
                    # 標記這個 ticker 組合已處理
                    processed_business_keys_in_this_run.add(business_key)

                    new_hash = row['row_hash']
                    if source_id in existing_map_by_id:
                        existing = existing_map_by_id[source_id]

                        if existing['hash'] != new_hash:
                            update_buffer.append({
                                'id': existing['id'],
                                'company_id': row['company_id'],
                                'ticker_symbol': row['ticker_symbol'],
                                'exchange_symbol': row['exchange_symbol'],
                                'country_id': row['country_id'],
                                'updated_at': datetime.now(TW_TZ)
                            })
                        else:
                            total_skipped+=1

                    else:
                        if business_key in existing_keys:
                            continue

                        insert_buffer.append({
                            'trading_item_id': source_id,
                            'company_id': row['company_id'],
                            'ticker_symbol': row['ticker_symbol'],
                            'exchange_symbol': row['exchange_symbol'],
                            'country_id': row['country_id'],
                            'created_at': datetime.now(TW_TZ),
                            'updated_at': datetime.now(TW_TZ)
                        })

                # 批次寫入
                if len(insert_buffer) >= MYSQL_BATCH_SIZE:
                    await _batch_execute(db,insert_buffer,is_update=False)
                    total_inserted+=len(insert_buffer)
                    insert_buffer = []

                if len(update_buffer) >= MYSQL_BATCH_SIZE:
                    await _batch_execute(db,update_buffer,is_update=True)
                    total_updated+=len(update_buffer)
                    update_buffer = []

        # 剩餘 Buffer
        if insert_buffer:
            await _batch_execute(db,insert_buffer,is_update=False)
            total_inserted+=len(insert_buffer)

        if update_buffer:
            await _batch_execute(db,update_buffer,is_update=True)
            total_updated+=len(update_buffer)

        # 刪除 Snowflake 已不存在的本地資料
        total_deleted = 0
        delete_ids = [
            info['id'] for tid,info in existing_map_by_id.items()
            if tid not in sf_trading_item_ids
        ]

        if delete_ids:
            for i in range(0,len(delete_ids),MYSQL_BATCH_SIZE):
                batch = delete_ids[i:i+MYSQL_BATCH_SIZE]
                await db.execute(
                    text('DELETE FROM tickers WHERE id IN :ids'),
                    {'ids': tuple(batch)}
                )
                await db.commit()
                total_deleted+=len(batch)

        elapsed = round(time.perf_counter()-start_time,3)

        return {
            'success': True,
            'message': f'Sync completed. Inserted: {total_inserted}, Updated: {total_updated}, Skipped: {total_skipped}, Deleted: {total_deleted}',
            'elapsed_seconds': elapsed
        }

async def _sync_single_table(
    sf_engine: Engine,
    db: AsyncSession,
    SourceModel: Type,
    TargetModel: Type,
    mapping: Dict[str,str],
    pk_mapping: str,
    target_pk: str
):
    sf_records = []
    try:
        with sf_engine.connect() as conn:
            stmt = select(SourceModel)
            result = conn.execute(stmt)
            for row in result:
                sf_records.append(row)
    except Exception as e:
        raise e
    
    if not sf_records: return
    
    existing_map = {}
    try:
        stmt = select(TargetModel)
        result = await db.execute(stmt)
        rows = result.scalars().all()
        for row in rows:
            b_id = getattr(row,target_pk)
            existing_map[b_id] = row
    except Exception as e:
        raise e
    
    processed_ids = set()
    insert_count = 0
    update_count = 0
    
    for sf_row in sf_records:
        src_val_dict = sf_row._mapping if hasattr(sf_row,'_mapping') else sf_row
        
        src_id = src_val_dict[pk_mapping]
        processed_ids.add(src_id)
        
        target_data = {}
        for src_attr,target_attr in mapping.items():
            target_data[target_attr] = src_val_dict[src_attr]
        
        if src_id in existing_map:
            # update
            target_obj = existing_map[src_id]
            is_change = False
            for k,v in target_data.items():
                if getattr(target_obj,k) != v:
                    setattr(target_obj,k,v)
                    is_change = True
            
            if is_change:
                update_count+=1
                db.add(target_obj)
        else:
            # insert
            new_obj = TargetModel(**target_data)
            db.add(new_obj)
            insert_count+=1
    
    delete_count = 0
    for b_id,target_obj in existing_map.items():
        if b_id not in processed_ids:
            await db.delete(target_obj)
            delete_count+=1
    
    # commit
    try:
        await db.commit()
    except Exception as e:
        await db.rollback()
        raise e
    
async def sync_status_and_type(sf_engine: Engine,db: AsyncSession):
    async with AsyncJobTracker('sync_status_and_type',session=db):
        start_time = time.perf_counter()
        
        await _sync_single_table(
            sf_engine=sf_engine,
            db=db,
            SourceModel=CIQCompanyStatus,
            TargetModel=CompanyStatus,
            mapping={
                'COMPANYSTATUSTYPEID': 'status_id',
                'COMPANYSTATUSTYPENAME': 'status_name'
            },
            pk_mapping='COMPANYSTATUSTYPEID',
            target_pk='status_id'
        )
        await _sync_single_table(
            sf_engine=sf_engine,
            db=db,
            SourceModel=CIQCompanyType,
            TargetModel=CompanyType,
            mapping={
                'COMPANYTYPEID': 'type_id',
                'COMPANYTYPENAME': 'type_name'
            },
            pk_mapping='COMPANYTYPEID',
            target_pk='type_id'
        )
        
        return {
            'success': True,
            'message': 'Status and Type sync completed successfully',
            'elapsed_seconds': round(time.perf_counter()-start_time,3)
        }
