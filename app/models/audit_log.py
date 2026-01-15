from sqlalchemy import Column,Integer,String,DateTime,text,TEXT,Index
from app.core.database import Base

class AuditLog(Base):
    __tablename__ = 'audit_log'
    __table__args__ = (
        Index('idx_table_record','table_name','record_id'),
        Index('idx_created_at','created_at'),
        {'comment': '資料更新歷程'}
    )
    
    id = Column(Integer,primary_key=True,autoincrement=True,comment='pk')
    batch_id = Column(String(36),nullable=True,comment='作業執行批次編號 uuid4')
    table_name = Column(String(50),nullable=False,comment='被更新的資料表')
    record_id = Column(Integer,nullable=False,comment='被更新的主鍵值')
    field_name = Column(String(30),nullable=False,comment='被更新的欄位名稱')
    old_val = Column(TEXT,nullable=True,comment='修改前的 value')
    new_val = Column(TEXT,nullable=True,comment='修改後的 value')
    source = Column(String(50),nullable=False,server_default='batch',comment='操作來源,例如 batch,api,manual')
    created_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP'),comment='建立時間')
