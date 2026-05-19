from fastapi import Depends,HTTPException,status,Request
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import SECRET_KEY
from app.core.jwt import jwt_handler
from app.core.database import get_read_db
from app.models.permission_setting import PermissionFeature,PermissionSetting,PermissionRole

security_api = HTTPBearer(auto_error=True)

# 路由 → feature_key 對應（硬編碼）
ROUTE_PERMISSION_MAP = {
    '/admin': 'dashboard',
    '/company-info': 'company_info',
    '/schedule': 'schedule',
    '/manul': 'data_update',
    '/va': 'data_update',
    '/transcript': 'transcript',
    '/forecast': 'forecast',
    '/users': 'user_management',
    '/permissions': 'permission_management',
}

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
    """JWT 解析，不碰 DB"""
    token = request.cookies.get('access_token')
    if not token:
        raise HTTPException(
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Location": "/login"}
        )
    try:
        payload = jwt_handler.decode_token(token)
        request.state.user = payload
        return payload
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers={"Location": "/login/logout"}
        )

async def load_permissions(request: Request,db: AsyncSession = Depends(get_read_db)):
    """白名單權限載入"""
    user = getattr(request.state,'user',None)
    if not user:
        request.state.permissions = set()
        return

    role_id = user.get('role_id')

    try:
        # 白名單查詢：有 row = 有權限
        perm_result,role_result = await db.execute(
            select(PermissionSetting.feature_key)
            .where(PermissionSetting.role_id==role_id)
        ), await db.execute(
            select(PermissionRole.role_name)
            .where(PermissionRole.role_id==role_id)
        )
        request.state.permissions = set(perm_result.scalars().all())
        # 將 role_name 注入 user payload 供 header 模板使用
        role_name = role_result.scalar()
        if role_name:
            request.state.user['role_name'] = role_name
    except Exception:
        request.state.permissions = set()

    # 路由存取檢查
    path = request.url.path
    for prefix,feature_key in ROUTE_PERMISSION_MAP.items():
        if path == prefix or path.startswith(prefix + '/'):
            if feature_key not in request.state.permissions:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail='Insufficient permissions'
                )
            break
