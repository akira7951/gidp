from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Optional
import traceback

from app.core.config import TIME_ZONE
from app.core.database import AsyncSessionLocal
from app.models.job_execution_logs import JobExecutionLogs

class AsyncJobTracker:
    def __init__(self, job_name: str,session: Optional[AsyncSession] = None):
        self.job_name = job_name
        self._external_session = session
        self._session: Optional[AsyncSession] = None
        self._owns_session = False
        self.log_entry = None

    async def __aenter__(self):
        if self._external_session:
            self._session = self._external_session
            self._owns_session = False
        else:
            self._session = AsyncSessionLocal()
            self._owns_session = True

        self.start_time = datetime.now(tz=ZoneInfo(TIME_ZONE))
        self.log_entry = JobExecutionLogs(
            job_name=self.job_name,
            status=None,
            start_time=self.start_time
        )
        
        try:
            self._session.add(self.log_entry)
            await self._session.commit()
            await self._session.refresh(self.log_entry)
        except Exception:
            await self._session.rollback()
            pass 
        
        return self

    async def __aexit__(self,exc_type,exc_val,exc_tb):
        end_time = datetime.now(tz=ZoneInfo(TIME_ZONE))
        duration = round((end_time-self.start_time).total_seconds(),2)

        self.log_entry.end_time = end_time
        self.log_entry.duration_seconds = duration

        if exc_type:
            self.log_entry.status = 'failed'
            self.log_entry.error_message = ''.join(traceback.format_exception(exc_type,exc_val,exc_tb))
        else:
            self.log_entry.status = 'success'

        try:
            self._session.add(self.log_entry)
            await self._session.commit()
        except Exception:
            await self._session.rollback()
        finally:
            if self._owns_session:
                await self._session.close()
