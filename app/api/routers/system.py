from fastapi import APIRouter,Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.api.services import system_service

router = APIRouter()

@router.post('/flush-ram',summary='釋放記憶體')
async def flush_ram(db: AsyncSession = Depends(get_db)):
    """
    Manually trigger a system memory flush (drop_caches)
    
    Requires sudo privileges for the application user
    """
    return await system_service.flush_ram(db)
