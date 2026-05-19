from fastapi import APIRouter,Depends,Request,Path
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.commonResponse import AppResponse
from app.schemas.userCreateSchema import UserCreateSchema
from app.schemas.userUpdateSchema import UserUpdateSchema
from app.core.database import get_read_db,get_db
from app.api.services import admin_user_service

router = APIRouter()

@router.get('',summary='User Management',response_class=HTMLResponse)
async def user_index(
    request: Request,
    db: AsyncSession = Depends(get_read_db)
):
    return await admin_user_service.user_list_index(request=request,db=db)

@router.post('',summary='Create user account',response_model=AppResponse)
async def create_account(
    user_data: UserCreateSchema,
    db: AsyncSession = Depends(get_db)
):
    return await admin_user_service.create_account(user_data,db)

@router.put('/{uid}',summary='Update user account')
async def update_user(
    user_data: UserUpdateSchema,
    uid: int = Path(...,description='User ID'),
    db: AsyncSession = Depends(get_db)
):
    return await admin_user_service.update_account(uid,user_data,db)

@router.delete('/{uid}',summary='Delete user account')
async def delete_user(
    uid: int = Path(...,description='User ID'),
    db: AsyncSession = Depends(get_db)
):
    return await admin_user_service.delete_account(uid,db)
