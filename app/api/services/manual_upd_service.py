from fastapi import Request
from fastapi.templating import Jinja2Templates
from sqlalchemy.future import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.api_schedule import APISchedule

templates = Jinja2Templates(directory='app/views')

async def manual_upd_index(request: Request,db: AsyncSession)->Jinja2Templates:
    result = await db.execute(
        select(APISchedule).order_by(APISchedule.api_name.asc())
    )
    sks = result.scalars().all()
    
    sk_list = [
        {
            'api_name': s.api_name,
            'endpoint': s.endpoint,
            'description': s.desc,
            'upd_time': s.upd_time
        }
        for s in sks
    ]
    
    return templates.TemplateResponse(
        'manualupd.html',
        {
            'request': request,
            'header_title': '自動化更新數據',
            'sk_list': sk_list
        }
    )