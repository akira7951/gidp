from sqlalchemy.ext.asyncio import AsyncSession
from app.models.audit_log import AuditLog
import uuid

class AuditLogger:
    """
    AuditLogger 用於統一管理資料異動紀錄的寫入
    """
    def __init__(self,db: AsyncSession):
        self.db = db
    
    async def log_single(
        self,
        table_name: str,
        record_id: int,
        field_name: str,
        old_val: str | None,
        new_val: str | None,
        source: str = 'api',
    ):
        """
        寫入單筆 Audit Log
        """
        entry = AuditLog(
            batch_id=str(uuid.uuid4()),
            table_name=table_name,
            record_id=record_id,
            field_name=field_name,
            old_val=old_val,
            new_val=new_val,
            source=source
        )
        self.db.add(entry)
        await self.db.flush()
        await self.db.commit()
    
    async def log_many(self,items: list[dict]):
        """
        多筆 Audit Log 寫入 items 格式如下：
        
        [
            {
                'table_name': '...',
                'record_id': 1,
                'field_name': 'name',
                'old_val': 'A',
                'new_val': 'B',
                'source': 'api'
            }
        ]
        """
        
        batch_id = str(uuid.uuid4())
        entries = [
            AuditLog(**{**item,'batch_id': batch_id})
            for item in items
        ]
        
        self.db.add_all(entries)
        await self.db.flush()
        await self.db.commit()
