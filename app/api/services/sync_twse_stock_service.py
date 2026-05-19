import logging
import requests
import asyncio
import time
from bs4 import BeautifulSoup
from datetime import datetime
from typing import List,Dict,Any
from fastapi import HTTPException,status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select,update,insert,bindparam
from sqlalchemy.exc import SQLAlchemyError
from concurrent.futures import ThreadPoolExecutor

from app.models.stock_tw import StockTW
from app.utils.job_tracker import AsyncJobTracker
from app.utils.time import TimeService

logger = logging.getLogger(__name__)

class _TWSEStockConfig:
    URL = 'https://isin.twse.com.tw/isin/C_public.jsp'
    URL_INNOVATIVE = f'{URL}?strMode=1' # 未上市上櫃
    URL_LISTED = f'{URL}?strMode=2' # 上市
    URL_OTC = f'{URL}?strMode=4' # 上櫃
    URL_EMERGING = f'{URL}?strMode=5' # 興櫃
    TIMEOUT = 30
    ENCODING = 'big5'

def _scrape_worker(url: str,market_segment: int)->List[Dict[str,Any]]:
    """執行 http 請求與 html 解析"""
    data = []
    try:
        res = requests.get(url,timeout=_TWSEStockConfig.TIMEOUT)
        res.encoding = _TWSEStockConfig.ENCODING
        
        if res.status_code != 200:
            logger.error(f'HTTP Error {res.status_code} for {url}')
            return data
        soup = BeautifulSoup(res.text,'html.parser')
        rows = soup.find_all('tr')
        
        # strMode=1 (未上市上櫃) 只有6個欄沒有市場別欄位
        # strMode=2/4/5 有7個欄 包含市場別
        has_market_col = market_segment != 1
        min_cols = 7 if has_market_col else 6
        industry_idx = 4 if has_market_col else 3
        cfi_code_idx = 5 if has_market_col else 4
        
        for row in rows:
            cols = row.find_all('td')
            if len(cols) < min_cols: continue
            code_name_raw = cols[0].text.strip()
            parts = code_name_raw.split(maxsplit=1)
            if len(parts) != 2: continue
            
            stock_code,stock_name = parts[0],parts[1]
            date_str = cols[2].text.strip()
            listing_date = None
            if date_str:
                try:
                    listing_date = datetime.strptime(date_str,'%Y/%m/%d')
                except ValueError: pass
            
            entry = {
                'stock_code': stock_code,
                'stock_name': stock_name,
                'isin_code': cols[1].text.strip(),
                'listing_date': listing_date,
                'market_segment': market_segment,
                'industry': cols[industry_idx].text.strip() or None,
                'cfi_code': cols[cfi_code_idx].text.strip() or None
            }
            data.append(entry)
    except Exception as e:
        logger.error(f'爬蟲解析異常 ({url}): {str(e)}')
    
    return data

class TwseStockEtlPipeline:
    """封裝 etl: extract -> transform -> load"""
    def __init__(self,db: AsyncSession):
        self.db = db
    
    async def execute(self)->Dict[str,Any]:
        start_time = time.perf_counter()
        
        # extract & transform
        raw_data = await self._step_extract()
        if not raw_data:
            return {'success': True,'message': 'No data fetched (Skipped)','data': None}
        
        # load
        stats = await self._step_load(raw_data)
        
        return {
            'success': True,
            'message': 'TWSE Sync Completed',
            'elapsed_seconds': round(time.perf_counter()-start_time,3),
            'data': stats
        }
    
    async def _step_extract(self)->List[Dict[str,Any]]:
        loop = asyncio.get_running_loop()
        with ThreadPoolExecutor(max_workers=2) as executor:
            task_innovate = loop.run_in_executor(executor,_scrape_worker,_TWSEStockConfig.URL_INNOVATIVE,1)
            task_listed = loop.run_in_executor(executor,_scrape_worker,_TWSEStockConfig.URL_LISTED,2)
            task_otc = loop.run_in_executor(executor,_scrape_worker,_TWSEStockConfig.URL_OTC,4)
            task_emerging = loop.run_in_executor(executor,_scrape_worker,_TWSEStockConfig.URL_EMERGING,5)
            results = await asyncio.gather(task_innovate,task_listed,task_otc,task_emerging)
        
        total_data = results[0]+results[1]+results[2]+results[3]
        return total_data
    
    async def _step_load(self,source_data: List[Dict[str,Any]])->Dict[str,int]:
        existing_codes_result = await self.db.execute(select(StockTW.stock_code))
        existing_codes = set(existing_codes_result.scalars().all())
        
        to_insert = []
        to_update = []
        now_time = TimeService.taipei_now()
        
        for item in source_data:
            if item['stock_code'] in existing_codes:
                to_update.append({
                    'b_stock_code': item['stock_code'],
                    'b_stock_name': item['stock_name'],
                    'b_isin_code': item['isin_code'],
                    'b_listing_date': item['listing_date'],
                    'b_market_segment': item['market_segment'],
                    'b_industry': item['industry'],
                    'b_cfi_code': item['cfi_code'],
                    'b_updated_at': now_time
                })
            else:
                item['created_at'] = now_time
                item['updated_at'] = now_time
                to_insert.append(item)
        
        try:
            # bulk insert
            if to_insert:
                await self.db.execute(insert(StockTW),to_insert)
            
            # bulk update
            if to_update:
                stmt = (
                    update(StockTW.__table__)
                    .where(StockTW.stock_code==bindparam('b_stock_code'))
                    .values(
                        stock_name=bindparam('b_stock_name'),
                        isin_code=bindparam('b_isin_code'),
                        listing_date=bindparam('b_listing_date'),
                        market_segment=bindparam('b_market_segment'),
                        industry=bindparam('b_industry'),
                        cfi_code=bindparam('b_cfi_code'),
                        updated_at=bindparam('b_updated_at')
                    )
                    .execution_options(synchronize_session=False)
                )
                await self.db.execute(stmt,to_update)
            
            await self.db.commit()
            
            return {
                'total_source': len(source_data),
                'inserted': len(to_insert),
                'updated': len(to_update)
            }
        except SQLAlchemyError as e:
            await self.db.rollback()
            raise e

async def sync_twse_stocks(db: AsyncSession)->Dict[str,Any]:
    async with AsyncJobTracker('sync_twse_stocks',session=db):
        pipeline = TwseStockEtlPipeline(db)
        try:
            result = await pipeline.execute()
            return result
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f'Internal Server Error during Stock Sync: {str(e)}'
            )
