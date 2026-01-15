from datetime import datetime
from zoneinfo import ZoneInfo

from app.core.config import TIME_ZONE

class TimeService:
    """Centralized time provider for all application timestamps"""
    
    @staticmethod
    def utc_now()->datetime:
        return datetime.now(tz=ZoneInfo('UTC'))
    
    @staticmethod
    def now(zone: str)->datetime:
        return datetime.now(tz=ZoneInfo(zone))
    
    @staticmethod
    def taipei_now()->datetime:
        return TimeService.now(TIME_ZONE)
    
    @staticmethod
    def pst_now()->datetime:
        return TimeService.now('America/Los_Angeles')
