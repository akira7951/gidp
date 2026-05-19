from fastapi import status,HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select,func
from sqlalchemy.orm import aliased
import time,json,asyncio

from app.core.database import AsyncSessionLocal
from app.models.business_description import BusinessDescription
from app.models.business_description_long import BusinessDescriptionLong
from app.models.corporate_events import CorporateEvents
from app.models.corporate_future_events import CorporateFutureEvents
from app.models.company_products import CompanyProduct
from app.models.company_competitors import CompanyCompetitor
from app.models.tickers import Tickers
from app.models.company import Company
from app.models.country import Country
from app.models.company_status import CompanyStatus
from app.models.company_type import CompanyType
from app.models.simple_industry import SimpleIndustry
from app.utils.error_logger import ErrorLogger
from app.utils.ai_gemini import AIGemini
from app.utils.time import TimeService

E_LOGGER = ErrorLogger(service_name='company_profile')

EVENT_MODEL = {
    'historical': CorporateEvents,
    'upcoming': CorporateFutureEvents
}

# 公司概況
async def company_basic_info(cid: int,db: AsyncSession):
    start_time = time.perf_counter()
    
    try:
        query = (
            select(
                Company.company_id,
                Company.company_name,
                Tickers.ticker_symbol,
                Tickers.exchange_symbol,
                Company.city,
                CompanyStatus.status_name,
                CompanyType.type_name,
                Company.fax,
                Company.phone,
                Company.zip_code,
                Company.addr,
                Company.founded,
                SimpleIndustry.ind_desc,
                Country.name_en,
                Country.name_zh
            )
            .outerjoin(CompanyStatus,Company.status==CompanyStatus.status_id)
            .outerjoin(CompanyType,Company.type==CompanyType.type_id)
            .outerjoin(SimpleIndustry,Company.industry_id==SimpleIndustry.ind_id)
            .outerjoin(Country,Company.country_id==Country.country_id)
            .outerjoin(Tickers,Company.company_id==Tickers.company_id)
            .where(
                Company.company_id==cid,
                Company.country_id==Tickers.country_id
            )
        )
        
        result = await db.execute(query)
        row = result.one_or_none()
        
        if not row:
            exc = HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f'No company found for company_id={cid}'
            )
            await E_LOGGER.log_and_raise(exc,error_code=status.HTTP_404_NOT_FOUND)
        
        return {
            'success': True,
            'message': 'Company basic info retrieved successfully',
            'elapsed_seconds': round(time.perf_counter()-start_time,3),
            'data': dict(row._mapping)
        }
    except HTTPException:
        raise
    except Exception as e:
        await E_LOGGER.log_and_raise(e,error_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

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
            'data': events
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
async def get_company_competitors(cid: int,ticker_only: bool,db: AsyncSession):
    start_time = time.perf_counter()
    
    try:
        # 取每個 competitor 在其主要國家中 id 最小的那筆 ticker，避免一對多導致重複
        TickerMin = aliased(Tickers)
        ticker_min_subq = (
            select(func.min(TickerMin.id))
            .where(
                TickerMin.company_id==Company.company_id,
                TickerMin.country_id==Company.country_id
            )
            .correlate(Company)
            .scalar_subquery()
        )

        query = (
            select(
                Company.company_id,
                Company.company_name,
                Country.iso_alpha3,
                SimpleIndustry.ind_desc,
                Tickers.ticker_symbol,
                Tickers.exchange_symbol
            )
            .select_from(CompanyCompetitor)
            .outerjoin(Company,CompanyCompetitor.competitor_id==Company.company_id)
            .outerjoin(Country,Company.country_id==Country.country_id)
            .outerjoin(SimpleIndustry,Company.industry_id==SimpleIndustry.ind_id)
            .outerjoin(Tickers,Tickers.id==ticker_min_subq)
            .where(
                CompanyCompetitor.company_id==cid,
                Country.iso_alpha3.is_not(None)
            )
            .order_by(Company.company_name.asc())
        )

        # ticker_only=True 時，剔除沒有 ticker 的資料
        if ticker_only:
            query = query.where(
                Tickers.ticker_symbol.is_not(None),
                Tickers.exchange_symbol.is_not(None)
            )
        
        result = await db.execute(query)
        competitors = [dict(row) for row in result.mappings().all()]
        
        return {
            'success': True,
            'message': f'Competitors retrieved successfully, total: {len(competitors)}',
            'elapsed_seconds': round(time.perf_counter()-start_time,3),
            'data': competitors
        }
    except HTTPException:
        raise
    except Exception as e:
        await E_LOGGER.log_and_raise(e,error_code=status.HTTP_500_INTERNAL_SERVER_ERROR)
