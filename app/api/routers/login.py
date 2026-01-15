from fastapi import APIRouter,Request,Form,Depends
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.api.services import login_service

router = APIRouter()

@router.get('',response_class=HTMLResponse,summary='Login Page')
async def login_index(request: Request):
    return login_service.login_index(request=request)

@router.post('',summary='Login Action')
async def login_action(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db)
):
    data = {'email': username,'password': password}
    return await login_service.login_submit(request,db,data)

@router.get('/logout',summary='Logout')
async def logout(request: Request):
    return login_service.logout(request)
