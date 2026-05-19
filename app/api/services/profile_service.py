from fastapi import Request,HTTPException,status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.user_admin import UserAdmin
from app.models.permission_setting import PermissionRole
from app.schemas.passwordChangeSchema import PasswordChangeSchema
from app.api.services.auth_service import AuthService
from app.utils.time import TimeService

def get_current_user(request: Request):
    """從 JWT payload 取得當前登入者資訊"""
    user = getattr(request.state,'user',None)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail='Not authenticated'
        )
    return {
        'success': True,
        'data': {
            'uid': user.get('uid'),
            'name': user.get('name',''),
            'email': user.get('sub',''),
            'role_id': user.get('role_id'),
            'role_name': user.get('role_name','')
        }
    }

async def change_password(request: Request,data: PasswordChangeSchema,db: AsyncSession):
    """自行修改密碼"""
    user_payload = getattr(request.state,'user',None)
    if not user_payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail='Not authenticated'
        )

    uid = user_payload.get('uid')
    stmt = select(UserAdmin).where(UserAdmin.id==uid)
    result = await db.execute(stmt)
    user = result.scalars().first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='User not found'
        )

    # 驗證舊密碼
    if not AuthService.verify_password(data.current_password,user.password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='目前密碼不正確'
        )

    # 新密碼不可與舊密碼相同
    if AuthService.verify_password(data.new_password,user.password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='新密碼不可與舊密碼相同'
        )

    user.password = AuthService.get_password_hash(data.new_password)
    user.updated_at = TimeService.taipei_now()

    try:
        await db.commit()
    except Exception:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail='Internal Server Error'
        )

    return {'success': True,'message': '密碼修改成功，下次登入時生效'}
