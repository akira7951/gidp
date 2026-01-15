from fastapi import Depends,HTTPException,status,Request
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from fastapi.responses import RedirectResponse

from app.core.security import SECRET_KEY
from app.core.jwt import jwt_handler

security_api = HTTPBearer(auto_error=True)

async def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security_api)):
    token = credentials.credentials
    if token != SECRET_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail='Invalid or missing token',
            headers={"WWW-Authenticate": "Bearer"},
        )
    return token

async def verify_cookie(request: Request):
    token = request.cookies.get('access_token')
    
    if not token:
        raise HTTPException(
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Location": "/login"}
        )
    
    try:
        payload = jwt_handler.decode_token(token)
        return payload
    except Exception:
        # response = RedirectResponse(url='/login',status_code=status.HTTP_302_FOUND)
        # response.delete_cookie('access_token')
        raise HTTPException(
            status_code=status.HTTP_307_TEMPORARY_REDIRECT, 
            headers={"Location": "/login/logout"}
        )
