import traceback,inspect
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime
from zoneinfo import ZoneInfo

from app.models.error_logs import ErrorLogs
from app.core.database import AsyncSessionLocal
from app.core.config import ENVIRONMENT,TIME_ZONE

class ErrorLogger:
    """
    Async orm-based error logger
    
    Automatically writes exception to the error_logs table
    """
    
    def __init__(self,service_name: str,session: Optional[AsyncSession]=None):
        self.service_name = service_name
        self.environment = ENVIRONMENT
        self._external_session = session
    
    async def log(self,exc: Exception,*,error_code: int = 1000):
        """
        Logs the exception to the database
        - param exc: Exception
        - param error_code: Integer error code (default 1000)
        """
        
        async with AsyncSessionLocal() as session:
            try:
                tb = traceback.extract_tb(exc.__traceback__)
                if tb:
                    last = tb[-1]
                    file_name,function_name,line_number = last.filename,last.name,last.lineno
                else:
                    caller = inspect.currentframe().f_back.f_back if inspect.currentframe() else None
                    file_name = caller.f_code.co_filename if caller else None
                    function_name = caller.f_code.co_name if caller else None
                    line_number = caller.f_lineno if caller else None

                session.add(ErrorLogs(
                    error_code=error_code,
                    error_type=type(exc).__name__,
                    message=str(exc),
                    # stack_trace=traceback.format_exc(),
                    stack_trace = traceback.format_exc() if tb else str(exc),
                    environment=self.environment,
                    service_name=self.service_name,
                    file_name=file_name,
                    function_name=function_name,
                    line_number=line_number,
                    created_at=datetime.now(tz=ZoneInfo(TIME_ZONE))
                ))
                await session.commit()
            except Exception:
                await session.rollback()
            finally:
                if self._external_session is None:
                    await session.close()

    async def log_and_raise(self,exc: Exception,*,error_code: int = 1000):
        """
        Logs the exception and raise it immediately
        
        Can be used for HTTPException or any Exception
        """
        await self.log(exc,error_code=error_code)
        raise exc
        