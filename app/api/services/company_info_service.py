from fastapi import Request,HTTPException,status
from fastapi.templating import Jinja2Templates
from sqlalchemy import select,distinct,and_,func
from sqlalchemy.ext.asyncio import AsyncSession
import time

from app.schemas.commonResponse import AppResponse
from app.models.country import Country
from app.models.company import Company
from app.models.company_xref import CompanyXref
from app.models.company_status import CompanyStatus
from app.models.company_type import CompanyType
from app.models.simple_industry import SimpleIndustry
from app.models.business_description import BusinessDescription
from app.models.business_description_long import BusinessDescriptionLong
from app.models.company_products import CompanyProduct
from app.models.company_competitors import CompanyCompetitor
from app.models.corporate_events import CorporateEvents
from app.models.corporate_future_events import CorporateFutureEvents
from app.models.tickers import Tickers

templates = Jinja2Templates(directory='app/views')

# view 全球企業資訊
async def company_info_index(request: Request,db: AsyncSession)->Jinja2Templates:
    result = await db.execute(
        select(Country).where(Country.iso_alpha3 != None).order_by(Country.name_en.asc())
    )
    countries = result.scalars().all()
    
    country_list = [
        {
            'id': c.id,
            'country_id': c.country_id,
            'code': c.iso_alpha3,
            'name_en': c.name_en,
            'name_zh': c.name_zh,
            'snp_code': c.snp_code,
            'va_code': c.va_code
        }
        for c in countries
    ]
    
    return templates.TemplateResponse(
        'companyInfo.html',
        {
            'request': request,
            'header_title': '全球企業資訊',
            'country_list': country_list
        }
    )

# 交易所列表
async def get_exchange_list(country_id: int,db: AsyncSession)->AppResponse:
    start_time = time.perf_counter()
    
    result = await db.execute(
        select(distinct(Tickers.exchange_symbol))
        .where(Tickers.country_id==country_id)
        .order_by(Tickers.exchange_symbol.asc())
    )
    symbols = [row[0] for row in result.fetchall()]
    
    exchange_list = [
        {'code': s,'name': s}
        for s in symbols
    ]
    
    return {
        'success': True,
        'message': 'market list',
        'elapsed_seconds': round(time.perf_counter()-start_time,3),
        'data': {
            'exchange': exchange_list
        }
    }

def _chunk_list(items,size):
    for i in range(0,len(items),size):
        yield items[i:i+size]

# 公司列表
async def get_company_list(country_id: int,exchange_id: str,db: AsyncSession,batch_size: int=1000)->AppResponse:
    start_time = time.perf_counter()
    
    ticker_result = await db.stream(
        select(
            Tickers.company_id,
            Tickers.ticker_symbol
        ).where(
            Tickers.country_id==country_id,
            Tickers.exchange_symbol==exchange_id
        )
    )
    
    ticker_rows = []
    
    async for row in ticker_result:
        ticker_rows.append(row)
    
    if not ticker_rows:
        return []
    
    company_map_symbol = {cid: symbol for cid,symbol in ticker_rows}
    company_ids = list(company_map_symbol.keys())
    
    company_name_map = {}
    for batch in _chunk_list(company_ids,batch_size):
        company_result = await db.stream(
            select(
                Company.company_id,
                Company.company_name
            ).where(
                Company.country_id==country_id,
                Company.company_id.in_(batch)
            )
        )
        
        async for row in company_result:
            cid,name = row
            company_name_map[cid] = name
    
    result = []
    for cid,symbol in company_map_symbol.items():
        name = company_name_map.get(cid)
        if name:
            result.append({
                'company_id': cid,
                'code': symbol,
                'company_name': name
            })
    
    return {
        'success': True,
        'message': 'Company list',
        'elapsed_seconds': round(time.perf_counter()-start_time,3),
        'data': result
    }

# 基本資料
async def get_company_detail(cid: int,db: AsyncSession)->AppResponse:
    start_time = time.perf_counter()
    
    stmt = (
        select(
            Company.company_id,
            CompanyXref.va_cid,
            Company.city,
            Company.company_name,
            CompanyStatus.status_name,
            CompanyType.type_name,
            Company.phone,
            Company.fax,
            Company.zip_code,
            Company.addr,
            Company.founded,
            Company.webpage,
            SimpleIndustry.ind_desc,
            BusinessDescription.description.label('short_desc'),
            BusinessDescription.description_zh.label('short_desc_zh'),
            BusinessDescriptionLong.description.label('long_desc'),
            BusinessDescriptionLong.description_zh.label('long_desc_zh')
        )
        .select_from(Company)
        .join(CompanyXref,Company.company_id==CompanyXref.sp_cid,isouter=True)
        .join(CompanyStatus,Company.status==CompanyStatus.status_id,isouter=True)
        .join(CompanyType,Company.type==CompanyType.type_id,isouter=True)
        .join(SimpleIndustry,Company.industry_id==SimpleIndustry.ind_id,isouter=True)
        .join(BusinessDescription,Company.company_id==BusinessDescription.company_id,isouter=True)
        .join(BusinessDescriptionLong,Company.company_id==BusinessDescriptionLong.company_id,isouter=True)
        .where(Company.company_id==cid)
    )
    
    result = await db.execute(stmt)
    row = result.first()
    
    if not row:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f'Company not found'
        )
        
    addr_json = row.addr or {}
    
    field_map = {
        'id': row.company_id,
        'va_cid': row.va_cid,
        'c_name': row.company_name,
        'city': row.city,
        'status': row.status_name,
        'type': row.type_name,
        'industry': row.ind_desc,
        'phone': row.phone,
        'fax': row.fax,
        'zip_code': row.zip_code,
        'addr1': addr_json.get('street1'),
        'addr2': addr_json.get('street2'),
        'addr3': addr_json.get('street3'),
        'addr4': addr_json.get('street4'),
        'founded': row.founded.isoformat() if row.founded else '',
        'webpage': row.webpage,
        'short_desc': row.short_desc,
        'short_desc_zh': row.short_desc_zh,
        'long_desc': row.long_desc,
        'long_desc_zh': row.long_desc_zh
    }
    response = {k: (v if v is not None else '') for k,v in field_map.items()}
    
    return {
        'success': True,
        'message': 'Company detail fetched successfully',
        'elapsed_seconds': round(time.perf_counter()-start_time,3),
        'data': response
    }

# 產品介紹
async def get_product_list(cid: int,db: AsyncSession)->AppResponse:
    start_time = time.perf_counter()
    
    try:
        stmt = (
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

        result = await db.execute(stmt)
        rows = result.all()

        if not rows:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='No products found'
            )

        data = [
            {'title': row.product_name,'desp': row.product_desp}
            for row in rows
        ]
        
        return {
            'success': True,
            'message': 'Product list retrieved successfully',
            'elapsed_seconds': round(time.perf_counter()-start_time,3),
            'data': data
        }
    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Internal Server Error: {str(e)}'
        )

# 競爭者
async def get_competitor(cid: int,db: AsyncSession)->AppResponse:
    start_time = time.perf_counter()
    
    try:
        stmt = (
            select(
                CompanyCompetitor.competitor_id,
                Company.company_name,
                SimpleIndustry.ind_desc,
                Country.name_zh,
                func.max(Tickers.ticker_symbol).label('ticker_symbol'),
                func.max(Tickers.exchange_symbol).label('exchange_symbol')
            )
            .select_from(CompanyCompetitor)
            .join(Company,CompanyCompetitor.competitor_id==Company.company_id,isouter=True)
            .join(SimpleIndustry,Company.industry_id==SimpleIndustry.ind_id,isouter=True)
            .join(Country,Company.country_id==Country.country_id,isouter=True)
            .join(
                Tickers,
                and_(
                    Company.company_id==Tickers.company_id,
                    Company.country_id==Tickers.country_id
                ),
                isouter=True
            )
            .where(
                CompanyCompetitor.company_id==cid,
                Tickers.ticker_symbol.is_not(None),
                Tickers.exchange_symbol.is_not(None)
            )
            .group_by(
                CompanyCompetitor.competitor_id,
                Company.company_name,
                SimpleIndustry.ind_desc,
                Country.name_zh
            )
            .order_by(Company.company_name.asc())
        )
        
        result = await db.execute(stmt)
        rows = result.all()
        
        if not rows:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail='No competitor found'
            )

        data = [
            {
                'competitor_id': row.competitor_id,
                'company_name': row.company_name,
                'ind': row.ind_desc,
                'country': row.name_zh,
                'ticker_symbol': row.ticker_symbol,
                'exchange_symbol': row.exchange_symbol
            }
            for row in rows
        ]
        
        return {
            'success': True,
            'message': 'Competitor list retrieved successfully',
            'elapsed_seconds': round(time.perf_counter()-start_time,3),
            'data': data
        }
    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f'Internal Server Error: {str(e)}'
        )

# 事件 & 未來事件
async def get_events(cid: int,future: bool,db: AsyncSession)->AppResponse:
    start_time = time.perf_counter()
    
    MODEL = CorporateFutureEvents if future else CorporateEvents
    
    stmt = (
        select(
            MODEL.headline,
            MODEL.summary,
            MODEL.announce_at_utc,
            MODEL.event_at_utc,
            MODEL.event_type
        )
        .where(MODEL.company_id==cid)
        .order_by(MODEL.announce_at_utc.desc())
    )
    
    result = await db.execute(stmt)
    rows = result.all()
    
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='event not found'
        )
    
    data = [
        {
            'title': r.headline,
            'summary': r.summary,
            'announce_at_utc': r.announce_at_utc, # 公告日期
            'event_at_utc': r.event_at_utc, # 重要日期
            'type': r.event_type
        }
        for r in rows
    ]
    
    return {
        'success': True,
        'message': 'Event list retrieved successfully',
        'elapsed_seconds': round(time.perf_counter()-start_time,3),
        'data': data
    }
