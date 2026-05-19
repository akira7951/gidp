import logging
import re
import time
from fastapi import status,HTTPException
from typing import Optional
from pydantic import BaseModel,field_validator,model_validator
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.forecast import ForecastReport

logger = logging.getLogger(__name__)

_DATE_RE = re.compile(r'^\d{4}-\d{2}-\d{2}$')

class ForecastQueryParams(BaseModel):
    """預測報告查詢參數驗證"""
    stock_code: str
    type: str
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    sort: str = 'asc'

    @field_validator('stock_code')
    @classmethod
    def validate_stock_code(cls,v):
        if not v or not v.strip():
            raise ValueError('stock_code is required')
        if len(v) > 10:
            raise ValueError('stock_code must not exceed 10 characters')
        return v.strip()

    @field_validator('type')
    @classmethod
    def validate_type(cls,v):
        if v not in ('annual','quarterly'):
            raise ValueError('Invalid type parameter, must be annual or quarterly')
        return v

    @field_validator('sort')
    @classmethod
    def validate_sort(cls,v):
        v = (v or 'asc').lower()
        if v not in ('asc','desc'):
            raise ValueError('Invalid sort parameter, must be asc or desc')
        return v

    @field_validator('start_date','end_date')
    @classmethod
    def validate_date_format(cls,v):
        if v and not _DATE_RE.match(v):
            raise ValueError('Invalid date format, expected YYYY-MM-DD')
        return v

    @model_validator(mode='after')
    def validate_date_range(self):
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError('start_date_released must not be later than end_date_released')
        return self

def _validate_params(stock_code: str,type: str,start_date: Optional[str],end_date: Optional[str],sort: Optional[str])->ForecastQueryParams:
    """統一驗證失敗時拋出 HTTPException 400"""
    try:
        return ForecastQueryParams(
            stock_code=stock_code,
            type=type,
            start_date=start_date,
            end_date=end_date,
            sort=sort or 'asc'
        )
    except Exception as e:
        msg = str(e)
        if hasattr(e,'errors'):
            errors = e.errors()
            msg = errors[0].get('msg','Validation failed') if errors else str(e)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=msg
        )

async def get_forecast(stock_code: str,type: str,start_date: Optional[str],end_date: Optional[str],sort: Optional[str],db: AsyncSession):
    start_time = time.perf_counter()

    # input 驗證
    params = _validate_params(stock_code,type,start_date,end_date,sort)

    # 查詢
    try:
        stmt = (
            select(ForecastReport)
            .options(selectinload(ForecastReport.periods))
            .where(
                ForecastReport.stock_code==params.stock_code,
                ForecastReport.forecast_type==params.type,
                ForecastReport.is_published==1
            )
        )

        if params.start_date:
            stmt = stmt.where(ForecastReport.date_released >= params.start_date)
        if params.end_date:
            stmt = stmt.where(ForecastReport.date_released <= params.end_date)

        order_fn = ForecastReport.date_released.asc() if params.sort == 'asc' else ForecastReport.date_released.desc()
        order_id = ForecastReport.id.asc() if params.sort == 'asc' else ForecastReport.id.desc()
        stmt = stmt.order_by(order_fn,order_id)

        result = await db.execute(stmt)
        reports = result.scalars().all()
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f'Forecast query failed for {params.stock_code}: {e}')
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail='Query failed, please try again later'
        )

    if not reports:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f'No forecast reports found for stock_code {params.stock_code}'
        )

    # 回傳結構組合
    data = []
    for r in reports:
        periods = sorted(r.periods,key=lambda p: p.period_index) if r.periods else []
        data.append({
            'id': r.id,
            'stock_code': r.stock_code,
            'forecast_base_year': r.forecast_base_year,
            'date_released': r.date_released.strftime('%Y-%m-%d') if r.date_released else None,
            'investment_bank': r.bank.name if r.bank else None,
            'type_of_inv_bank': r.bank.type_code if r.bank else None,
            'point_of_view': r.point_of_view,
            'periods': [
                {
                    'period_index': p.period_index,
                    'eps': float(p.eps) if p.eps is not None else None,
                    'revenue': float(p.revenue) if p.revenue is not None else None,
                    'gross_margin': float(p.gross_margin) if p.gross_margin is not None else None,
                    'operating_margin': float(p.operating_margin) if p.operating_margin is not None else None
                }
                for p in periods
            ]
        })

    return {
        'success': True,
        'message': f'Retrieved {len(data)} forecast reports for {params.stock_code}',
        'elapsed_seconds': round(time.perf_counter()-start_time,3),
        'data': {
            'total': len(data),
            'reports': data
        }
    }
