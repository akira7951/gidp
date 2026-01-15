from fastapi import status,HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import time,json,asyncio

from app.core.database import AsyncSessionLocal
from app.models.business_description import BusinessDescription
from app.models.business_description_long import BusinessDescriptionLong
from app.models.corporate_events import CorporateEvents
from app.models.corporate_future_events import CorporateFutureEvents
from app.models.company_products import CompanyProduct
from app.models.company_competitors import CompanyCompetitor
from app.models.company import Company
from app.models.country import Country
from app.utils.error_logger import ErrorLogger
from app.utils.ai_gemini import AIGemini
from app.utils.time import TimeService

E_LOGGER = ErrorLogger(service_name='company_profile')

EVENT_MODEL = {
    'historical': CorporateEvents,
    'upcoming': CorporateFutureEvents
}

# 公司長短介紹 - 支援中英文
async def company_description_translate(cid: int,lang: str,db: AsyncSession):
    start_time = time.perf_counter()
    
    try:
        # query short & long description
        stmt = (
            select(
                BusinessDescription,
                BusinessDescriptionLong
            )
            .join(
                BusinessDescriptionLong,
                BusinessDescription.company_id==BusinessDescriptionLong.company_id,
                isouter=True
            )
            .where(BusinessDescription.company_id==cid)
        )

        result = await db.execute(stmt)
        short_desc,long_desc = result.one_or_none() or (None,None)

        if not short_desc and not long_desc:
            exc = HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f'No description found for this company ({cid})'
            )
            await E_LOGGER.log_and_raise(exc,error_code=status.HTTP_404_NOT_FOUND)

        # lang -> en 直接回傳不翻譯
        if lang == 'en':
            return {
                'success': True,
                'message': 'English content returned directly',
                'elapsed_seconds': round(time.perf_counter()-start_time,3),
                'data': {
                    'short': short_desc.description if short_desc else None,
                    'long': long_desc.description if long_desc else None
                },
            }

        ai_gemini = AIGemini()
        models_to_update = []

        targets = [
            ('short',short_desc),
            ('long',long_desc)
        ]

        result_payload = {'short': None,'long': None}
        TRANSLATION_TIMEOUT = 900.0

        for key,model in targets:
            if not model:
                continue
            
            # 若已有中文直接使用
            if model.description_zh:
                result_payload[key] = model.description_zh
                continue
            
            # 空字串 or null 不翻譯
            if not model.description:
                result_payload[key] = ''
                continue
            
            translated_text = model.description # 若失敗則使用原文

            try:
                translated_text = await asyncio.wait_for(
                    ai_gemini.translate(text=model.description),
                    timeout=TRANSLATION_TIMEOUT
                )

                model.description_zh = translated_text
                model.last_translated_at = TimeService.taipei_now()
                models_to_update.append(model)
            except asyncio.TimeoutError:
                await E_LOGGER.log(
                    f'Translation TIMEOUT ({TRANSLATION_TIMEOUT}s) for company {cid} - {key}',
                    error_code=status.HTTP_504_GATEWAY_TIMEOUT
                )
            except Exception as e:
                await E_LOGGER.log_and_raise(
                    f'Translation Failed for company {cid} - {key}: {str(e)}',
                    error_code=status.HTTP_500_INTERNAL_SERVER_ERROR
                )

            # default to original text if translation failed
            result_payload[key] = translated_text

        if models_to_update:
            db.add_all(models_to_update)
            await db.commit()

        return {
            'success': True,
            'message': 'Translation completed',
            'elapsed_seconds': round(time.perf_counter()-start_time,3),
            'data': result_payload
        }
    except HTTPException:
        raise
    except Exception as e:
        await E_LOGGER.log_and_raise(e,error_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

# 公司長短介紹 - 支援中英文 stream mode SSE Response
async def company_description_translate_stream(cid: int,lang: str):
    async with AsyncSessionLocal() as db:
        try:
            stmt = (
                select(BusinessDescription,BusinessDescriptionLong)
                .join(
                    BusinessDescriptionLong,
                    BusinessDescription.company_id==BusinessDescriptionLong.company_id,
                    isouter=True
                )
                .where(BusinessDescription.company_id==cid)
            )

            result = await db.execute(stmt)
            short_desc,long_desc = result.one_or_none() or (None,None)

            if not short_desc and not long_desc:
                yield json.dumps({'error': f'No description found for company {cid}'},ensure_ascii=False)+'\n'
                return

            if lang == 'en':
                payload = {
                    'short': short_desc.description if short_desc else None,
                    'long': long_desc.description if long_desc else None
                }
                yield json.dumps({'section': 'all','data': payload,'is_finished': True},ensure_ascii=False)+'\n'
                return

            ai_gemini = AIGemini()
            models_to_update = []

            targets = [
                ('short',short_desc),
                ('long',long_desc)
            ]

            for key,model in targets:
                if not model or not model.description:
                    yield json.dumps({'section': key,'content': None,'is_finished': True},ensure_ascii=False)+'\n'
                    continue

                if model.description_zh:
                    yield json.dumps({
                        'section': key,
                        'content': model.description_zh,
                        'is_finished': True
                    },ensure_ascii=False)+'\n'
                    continue

                full_translated_text = ''

                try:
                    # translate_stream
                    async for chunk_text in ai_gemini.translate_stream(text=model.description):
                        if chunk_text:
                            full_translated_text+=chunk_text
                            yield json.dumps({
                                'section': key,
                                'content': chunk_text,
                                'is_finished': False
                            },ensure_ascii=False)+'\n'

                            await asyncio.sleep(0)
                except Exception as e:
                    await E_LOGGER.log(e)
                    yield json.dumps({'section': key,'error': f'Translation error: {str(e)}'},ensure_ascii=False)+'\n'
                
                yield json.dumps({
                    'section': key,
                    'content': '',
                    'is_finished': True
                },ensure_ascii=False)+'\n'

                if full_translated_text:
                    model.description_zh = full_translated_text
                    model.last_translated_at = TimeService.taipei_now()
                    models_to_update.append(model)

            if models_to_update:
                db.add_all(models_to_update)
                await db.commit()

        except Exception as e:
            await E_LOGGER.log(e)
            yield json.dumps({'error': 'Internal Server Error'},ensure_ascii=False)+'\n'

# 企業事件 & 未來事件
async def corporate_events(cid: int,event_type: str,db: AsyncSession):
    start_time = time.perf_counter()
    
    try:
        model = EVENT_MODEL.get(event_type)
        if not model:
            exc = HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported event_type '{event_type}'. Available: {list(EVENT_MODEL.keys())}"
            )
            await E_LOGGER.log_and_raise(exc,error_code=status.HTTP_400_BAD_REQUEST)

        fields = {
            model.headline,
            model.summary,
            model.announce_at,
            model.announce_at_utc,
            model.created_at_utc,
            model.updated_at_utc,
            model.event_at_utc,
            model.event_type
        }

        query = (
            select(*fields)
            .where(model.company_id==cid)
            .order_by(model.announce_at.desc())
        )

        rows = (await db.execute(query)).all()

        if not rows:
            exc = HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No events found for company {cid} using type '{event_type}'"
            )
            await E_LOGGER.log_and_raise(exc,error_code=status.HTTP_404_NOT_FOUND)

        events = [dict(row._mapping) for row in rows]

        return {
            'success': True,
            'message': f'Events retrieved successfully (type={event_type})',
            'elapsed_seconds': round(time.perf_counter()-start_time,3),
            'data': {'event': events}
        }
    except HTTPException:
        raise
    except Exception as e:
        await E_LOGGER.log_and_raise(e,error_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

# 企業產品
async def company_products(cid: int,db: AsyncSession):
    start_time = time.perf_counter()
    
    try:
        query = (
            select(
                CompanyProduct.product_name,
                CompanyProduct.product_desp
            )
            .where(
                CompanyProduct.company_id==cid,
                CompanyProduct.product_desp.is_not(None)
            )
            .order_by(CompanyProduct.product_name.asc())
        )

        result = await db.execute(query)
        records = result.all()

        if not records:
            exc = HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f'No product information found for company_id={cid}'
            )
            await E_LOGGER.log_and_raise(exc,error_code=status.HTTP_404_NOT_FOUND)

        data = [{'title': name,'desp': desp} for name,desp in records]

        return {
            'success': True,
            'message': 'Product information retrieved successfully',
            'elapsed_seconds': round(time.perf_counter()-start_time,3),
            'data': data
        }
    except HTTPException:
        raise
    except Exception as e:
        await E_LOGGER.log_and_raise(e,error_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

# 企業競爭者
async def get_company_competitors(cid: int,db: AsyncSession):
    start_time = time.perf_counter()
    
    try:
        query = (
            select(
                Company.company_id,
                Company.company_name,
                Country.name_zh,
                Country.name_en
            )
            .join(CompanyCompetitor,CompanyCompetitor.competitor_id==Company.company_id)
            .join(Country,Company.country_id==Country.country_id,isouter=True)
            .where(CompanyCompetitor.company_id==cid)
        )
        
        result = await db.execute(query)
        competitors = [dict(row) for row in result.mappings().all()]
        
        return {
            'success': True,
            'message': 'Competitors retrieved successfully',
            'elapsed_seconds': round(time.perf_counter()-start_time,3),
            'data': {'competitors': competitors}
        }
    except HTTPException:
        raise
    except Exception as e:
        await E_LOGGER.log_and_raise(e,error_code=status.HTTP_500_INTERNAL_SERVER_ERROR)
