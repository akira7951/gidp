from fastapi import Request,status
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import COOKIE_SECURE,MAX_AGE,HTTP_ONLY
from app.api.services.auth_service import AuthService

templates = Jinja2Templates(directory='app/views')

def login_index(request: Request)->Jinja2Templates:
    return templates.TemplateResponse(
        'auth/login.html',{'request': request}
    )

async def login_submit(request: Request,db: AsyncSession,form_data: dict):
    try:
        auth_result = await AuthService.login_admin(db,form_data)
        access_token = auth_result['access_token']
        
        response = RedirectResponse(url='/admin',status_code=status.HTTP_302_FOUND)
        response.set_cookie(
            key='access_token',
            value=access_token,
            httponly=HTTP_ONLY, # 防止 XSS
            secure=COOKIE_SECURE, # 開發環境 False，正式環境(HTTPS)必須為 True
            samesite='lax', # 防止 csrf
            max_age=MAX_AGE
        )
        return response
    except Exception as e:
        error_msg = 'Incorrect username or password'
        return templates.TemplateResponse(
            'auth/login.html',
            {'request': request,'error': error_msg},
            status_code=status.HTTP_401_UNAUTHORIZED
        )

def logout(request: Request):
    response = RedirectResponse(url='/login',status_code=status.HTTP_302_FOUND)
    response.delete_cookie('access_token')
    return response
