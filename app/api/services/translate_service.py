from sqlalchemy import select,update,or_,and_
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List,Dict
import logging,asyncio,time

from app.models.business_description import BusinessDescription
from app.models.business_description_long import BusinessDescriptionLong
from app.models.business_description_translate import BusinessDescriptionTranslate
from app.utils.job_tracker import AsyncJobTracker
from app.utils.ai_gemini import AIGemini
from app.utils.time import TimeService

logger = logging.getLogger(__name__)

class CompanyTranslationPipeline:
    def __init__(self,db: AsyncSession):
        self.db = db
        self.ai_gemini = AIGemini()
        self.BATCH_SIZE = 50 # 每次從 DB 撈取的筆數
        self.CONCURRENCY = 5 # 同時對 Gemini 發出的 Request 數量 (控制 Token 速率)
        self.TIMEOUT = 180.0 # 單筆翻譯超時設定
    
    async def run(self,limit: int = 50)->Dict:
        start_time = time.perf_counter()
        total_processed = 0
        
        while True:
            fetch_limit = min(self.BATCH_SIZE,limit-total_processed)
            if fetch_limit <= 0:
                break
            
            stmt = (
                select(
                    BusinessDescriptionTranslate.cid,
                    BusinessDescription.description.label('short_desc'),
                    BusinessDescription.description_zh.label('short_desc_zh_check'),
                    BusinessDescriptionLong.description.label('long_desc'),
                    BusinessDescriptionLong.description_zh.label('long_desc_zh_check')
                )
                .join(BusinessDescription,BusinessDescriptionTranslate.cid==BusinessDescription.company_id,isouter=True)
                .join(BusinessDescriptionLong,BusinessDescriptionTranslate.cid==BusinessDescriptionLong.company_id,isouter=True)
                .where(
                    BusinessDescriptionTranslate.is_modified==0,
                    or_(
                        and_(
                            BusinessDescription.description.isnot(None),
                            BusinessDescription.description != '',
                            or_(
                                BusinessDescription.description_zh.is_(None),
                                BusinessDescription.description_zh == ''
                            )
                        ),
                        and_(
                            BusinessDescriptionLong.description.isnot(None),
                            BusinessDescriptionLong.description != '',
                            or_(
                                BusinessDescriptionLong.description_zh.is_(None),
                                BusinessDescriptionLong.description_zh == ''
                            )
                        )
                    )
                )
                .limit(fetch_limit)
            )
            
            result = await self.db.execute(stmt)
            batch_data = result.all()
            
            if not batch_data:
                break
            
            await self.process_batch(batch_data)
            
            count = len(batch_data)
            total_processed+=count
            
            await self.db.commit()
            
            if count < fetch_limit:
                break
            await asyncio.sleep(0.5)
        
        elapsed = round(time.perf_counter()-start_time,3)
        
        return {
            'success': True,
            'message': f'Translation pipeline completed. Processed {total_processed} records',
            'elapsed_seconds' : elapsed
        }
    
    async def process_batch(self,batch_data: List[any]):
        tasks = []
        semaphore = asyncio.Semaphore(self.CONCURRENCY)
        
        for row in batch_data:
            task = self.process_single_company(semaphore,row)
            tasks.append(task)
        
        await asyncio.gather(*tasks,return_exceptions=True)
    
    async def process_single_company(self,semaphore: asyncio.Semaphore,row)->Dict:
        """處理單一公司的翻譯邏輯"""
        async with semaphore:
            cid = row.cid
            
            try:
                translate_tasks = []
                
                if row.short_desc:
                    translate_tasks.append(self._translate_text(row.short_desc,'short'))
                else:
                    translate_tasks.append(self._dummy_result('short'))
                
                if row.long_desc:
                    translate_tasks.append(self._translate_text(row.long_desc,'long'))
                else:
                    translate_tasks.append(self._dummy_result('long'))
                
                results = await asyncio.gather(*translate_tasks)
                short_res,long_res = results[0],results[1]
                
                current_time = TimeService.taipei_now()
                
                if short_res['text']:
                    stmt_short = (
                        update(BusinessDescription)
                        .where(BusinessDescription.company_id==cid)
                        .values(
                            description_zh=short_res['text'],
                            last_translated_at=current_time
                        )
                    )
                    await self.db.execute(stmt_short)
                if long_res['text']:
                    stmt_long = (
                        update(BusinessDescriptionLong)
                        .where(BusinessDescriptionLong.company_id==cid)
                        .values(
                            description_zh=long_res['text'],
                            last_translated_at=current_time
                        )
                    )
                    await self.db.execute(stmt_long)
                
                await self.db.execute(
                    update(BusinessDescriptionTranslate)
                    .where(BusinessDescriptionTranslate.cid==cid)
                    .values(updated_at=current_time)
                )
                
                return {'cid': cid,'success': True}
            except Exception as e:
                logger.error(f'Error processing company {cid}: {e}')
                return {'cid': cid,'success': False}
    
    async def _translate_text(self,text: str,type_tag: str)->Dict:
        if not text:
            return {'type': type_tag,'text': None}
        try:
            translated = await asyncio.wait_for(
                self.ai_gemini.translate(text=text),
                timeout=self.TIMEOUT
            )
            return {'type': type_tag,'text': translated}
        except Exception as e:
            logger.warning(f'Gemini error on {type_tag}: {e}')
            return {'type': type_tag,'text': None}
    
    async def _dummy_result(self,type_tag: str):
        return {'type': type_tag,'text': None}

    def _has_content(self,text):
        return text is not None and len(str(text).strip()) > 0

async def translate_company_descriptions(db: AsyncSession,limit: int=100)->Dict:
    async with AsyncJobTracker('translate_description',session=db):
        pipeline = CompanyTranslationPipeline(db)
        return await pipeline.run(limit=limit)
