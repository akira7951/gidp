from fastapi import APIRouter,Depends,Request,Query
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_read_db,get_db
from app.api.services import admin_permission_service

router = APIRouter()

@router.get('',summary='Permission Settings',response_class=HTMLResponse)
async def permission_index(request: Request,db: AsyncSession = Depends(get_read_db)):
    return await admin_permission_service.permission_index(request=request,db=db)

@router.get('/role',summary='Get Role Permissions')
async def get_role_permissions(
    role_id: int = Query(...,description='角色 ID'),
    db: AsyncSession = Depends(get_read_db)
):
    return await admin_permission_service.get_role_permissions(role_id,db)

@router.put('',summary='Toggle Permission')
async def toggle_permission(data: dict,db: AsyncSession = Depends(get_db)):
    return await admin_permission_service.toggle_permission(data,db)

@router.post('/role',summary='Create Role')
async def create_role(data: dict,db: AsyncSession = Depends(get_db)):
    return await admin_permission_service.create_role(data,db)

@router.delete('/role',summary='Delete Role')
async def delete_role(
    role_id: int = Query(...,description='角色 ID'),
    db: AsyncSession = Depends(get_db)
):
    return await admin_permission_service.delete_role(role_id,db)
