from fastapi import Request,HTTPException,status
from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
import asyncio

from app.utils.time import TimeService
from app.api.services.auth_service import AuthService
from app.schemas.userCreateSchema import UserCreateSchema
from app.schemas.userUpdateSchema import UserUpdateSchema
from app.models.user_admin import UserAdmin
from app.models.permission_setting import PermissionRole

templates = Jinja2Templates(directory='app/views')

# view 使用者清單
async def user_list_index(request: Request,db: AsyncSession)->Jinja2Templates:
    user_stmt = (
        select(
            UserAdmin.id,
            UserAdmin.name,
            UserAdmin.email,
            UserAdmin.role_id,
            PermissionRole.role_name,
            UserAdmin.is_active,
            UserAdmin.last_login,
            UserAdmin.created_at
        )
        .outerjoin(PermissionRole,UserAdmin.role_id==PermissionRole.role_id)
        .order_by(UserAdmin.id.asc())
    )
    role_stmt = select(PermissionRole).order_by(PermissionRole.role_id.desc())
    
    user_result,role_result = await asyncio.gather(
        db.execute(user_stmt),
        db.execute(role_stmt)
    )

    return templates.TemplateResponse(
        'users.html',
        {
            'request': request,
            'header_title': '使用者帳號管理',
            'user_list': user_result.all(),
            'roles': role_result.scalars().all()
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
        role_id=user_data.role_id,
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

async def update_account(uid: int,user_data: UserUpdateSchema,db: AsyncSession):
    stmt = select(UserAdmin).where(UserAdmin.id==uid)
    result = await db.execute(stmt)
    user = result.scalars().first()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='User not found'
        )

    user.name = user_data.username
    user.role_id = user_data.role_id
    user.is_active = user_data.is_active
    if user_data.password:
        user.password = AuthService.get_password_hash(user_data.password)
    user.updated_at = TimeService.taipei_now()

    try:
        await db.commit()
        await db.refresh(user)
    except Exception:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail='Internal Server Error'
        )

    return {'success': True,'message': f'User {user_data.username} updated successfully'}
