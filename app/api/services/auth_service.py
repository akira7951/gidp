from fastapi import HTTPException,status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from datetime import datetime
from zoneinfo import ZoneInfo
import bcrypt

from app.core.config import TIME_ZONE
from app.core.jwt import jwt_handler
from app.models.user_admin import UserAdmin
from app.models.permission_setting import PermissionRole

class AuthService:
    @staticmethod
    def verify_password(plain_password: str,hashed_password: str)->bool:
        if isinstance(plain_password,str):
            plain_password = plain_password.encode('utf-8')
        if isinstance(hashed_password,str):
            hashed_password = hashed_password.encode('utf-8')
        return bcrypt.checkpw(plain_password,hashed_password)

    @staticmethod
    def get_password_hash(password: str)->str:
        if isinstance(password,str):
            password = password.encode('utf-8')
        salt = bcrypt.gensalt()
        return bcrypt.hashpw(password, salt).decode('utf-8')

    @classmethod
    async def login_admin(cls,db: AsyncSession,login_data: dict)->dict:
        email = login_data.get('email','').strip()
        password = login_data.get('password','').strip()
        
        # 查詢使用者（含角色名稱）
        stmt = (
            select(UserAdmin,PermissionRole.role_name)
            .outerjoin(PermissionRole,UserAdmin.role_id==PermissionRole.role_id)
            .where(UserAdmin.email==email)
        )
        result = await db.execute(stmt)
        row = result.first()
        user = row[0] if row else None
        role_name = row[1] if row else None
        
        # 驗證帳號是否存在
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail='Incorrect email or password',
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        # 驗證密碼
        if not cls.verify_password(password, user.password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail='Incorrect email or password',
                headers={"WWW-Authenticate": "Bearer"},
            )

        # 驗證帳號啟用狀態
        if not user.is_active:
             raise HTTPException(
                 status_code=status.HTTP_403_FORBIDDEN, 
                 detail='Account is disabled'
             )

        # 更新最後登入時間
        user.last_login = datetime.now(ZoneInfo(TIME_ZONE))
        try:
            await db.commit()
        except Exception:
            pass

        access_token = jwt_handler.create_access_token(
            data={'sub': user.email,'uid': user.id,'name': user.name,'role_id': user.role_id,'role_name': role_name or ''}
        )
        
        return {'access_token': access_token,'token_type': 'bearer'}
