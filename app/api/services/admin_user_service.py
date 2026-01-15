from fastapi import Request,HTTPException,status
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import re

from app.utils.time import TimeService
from app.api.services.auth_service import AuthService
from app.schemas.userCreateSchema import UserCreateSchema
from app.models.user_admin import UserAdmin

templates = Jinja2Templates(directory='app/views')

# view 使用者清單
async def user_list_index(request: Request,db: AsyncSession)->Jinja2Templates:
    stmt = select(UserAdmin).order_by(UserAdmin.id.asc())
    result = await db.execute(stmt)
    rows = result.scalars().all()
    
    return templates.TemplateResponse(
        'users.html',
        {
            'request': request,
            'header_title': '使用者帳號管理',
            'user_list': rows
        }
    )

async def create_account(user_data: UserCreateSchema,db: AsyncSession):
    stmt = select(UserAdmin).where(UserAdmin.email==user_data.email)
    result = await db.execute(stmt)
    existing_user = result.scalars().first()
    
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail='Account already exists'
        )
    
    hashed_password = AuthService.get_password_hash(user_data.password)
    now = TimeService.taipei_now()
    
    new_user = UserAdmin(
        email=user_data.email,
        password=hashed_password,
        name=user_data.username,
        is_active=True,
        created_at=now,
        updated_at=now
    )
    
    try:
        db.add(new_user)
        await db.commit()
        await db.refresh(new_user)
    except Exception:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail='Internal Server Error'
        )
    
    return {
        'success': True,'message': f'User {user_data.username} created successfully'
    }

async def delete_account(uid: int,db: AsyncSession):
    stmt = select(UserAdmin).where(UserAdmin.id==uid)
    result = await db.execute(stmt)
    user = result.scalars().first()
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f'User not found'
        )
    
    try:
        await db.delete(user)
        await db.commit()
    except Exception as e:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail='Internal Server Error'
        )
    
    return {'success': True,'message': 'User deleted successfully'}