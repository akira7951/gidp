from fastapi import APIRouter,Depends,Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.passwordChangeSchema import PasswordChangeSchema
from app.core.database import get_db
from app.api.services import profile_service

router = APIRouter()

@router.get('/me',summary='Get current user profile')
async def get_profile(request: Request):
    return profile_service.get_current_user(request)

@router.put('/password',summary='Change own password')
async def change_password(
    request: Request,
    data: PasswordChangeSchema,
    db: AsyncSession = Depends(get_db)
):
    return await profile_service.change_password(request,data,db)
