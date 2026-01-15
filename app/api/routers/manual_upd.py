from fastapi import APIRouter,Depends,Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.api.services import manual_upd_service

router = APIRouter()

@router.get('',summary='Manual update information',response_class=HTMLResponse)
async def manual_upd_page(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    return await manual_upd_service.manual_upd_index(request=request,db=db)
