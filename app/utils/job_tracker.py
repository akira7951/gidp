from sqlalchemy.ext.asyncio import AsyncSession
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Optional
import traceback

from app.core.config import TIME_ZONE
from app.core.database import AsyncSessionLocal
from app.models.job_execution_logs import JobExecutionLogs
from app.utils.system_monitor import SystemMonitor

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

        initial_stats = SystemMonitor.get_status_string()

        self.start_time = datetime.now(tz=ZoneInfo(TIME_ZONE))
        self.log_entry = JobExecutionLogs(
            job_name=self.job_name,
            status=None,
            start_time=self.start_time,
            system_info=f'Start: {initial_stats}',
            error_message=None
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

        # Refresh to avoid lazy load on expired attributes (aiomysql + sync lazy load = MissingGreenlet)
        try:
            await self._session.refresh(self.log_entry)
        except Exception:
            pass

        self.log_entry.end_time = end_time
        self.log_entry.duration_seconds = duration

        final_stats = SystemMonitor.get_status_string()
        
        if self.log_entry.system_info:
            self.log_entry.system_info += f'\nEnd:   {final_stats}'
        else:
            self.log_entry.system_info = f'End:   {final_stats}'
        
        if exc_type:
            self.log_entry.status = 'failed'
            tb_str = ''.join(traceback.format_exception(exc_type,exc_val,exc_tb))
            self.log_entry.error_message = tb_str
        else:
            self.log_entry.status = 'success'
            self.log_entry.error_message = None
        
        try:
            self._session.add(self.log_entry)
            await self._session.commit()
        except Exception:
            await self._session.rollback()
        finally:
            if self._owns_session:
                await self._session.close()
