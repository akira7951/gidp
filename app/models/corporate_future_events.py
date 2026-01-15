from sqlalchemy import Column,Integer,String,DateTime,text,TEXT
from app.core.database import Base

class CorporateFutureEvents(Base):
    __tablename__ = 'corporate_future_events'
    __table_args__ = (
        {'comment': '企業未來事件'}
    )
    
    id = Column(Integer,primary_key=True,autoincrement=True)
    company_id = Column(Integer,nullable=False,index=True,comment='公司 ID')
    event_uid = Column(Integer,nullable=False,index=True,comment='單一事件唯一識別碼')
    headline = Column(TEXT,nullable=False,comment='事件標題')
    summary = Column(TEXT,nullable=False,comment='事件內容摘要')
    tz_id = Column(Integer,nullable=True,comment='公告時間時區 ID')
    announce_at = Column(DateTime,nullable=False,comment='公告日期')
    announce_at_utc = Column(DateTime,nullable=False,comment='公告時間')
    created_at_utc = Column(DateTime,nullable=False,comment='寫入系統時間')
    updated_at_utc = Column(DateTime,nullable=False,comment='最後修改時間')
    event_at_utc = Column(DateTime,nullable=False,comment='事件主要日期')
    event_type = Column(String(80),nullable=False,comment='事件類型（Earnings、M&A 等）')
    ingested_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP'),comment='資料導入時間')
