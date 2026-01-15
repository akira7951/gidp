from sqlalchemy import Column,Integer,String,Date,DateTime,text,JSON
from app.core.database import Base

class APISchedule(Base):
    __tablename__ = 'api_schedule'
    __table__args__ = {
        'comment': 'API 排程 list'
    }
    
    id = Column(Integer,primary_key=True,index=True,autoincrement=True)
    api_name = Column(String(50),nullable=False,comment='API 名稱')
    endpoint = Column(String(80),nullable=False,comment='Endpoint')
    desc = Column(String(80),nullable=False,comment='功能描述')
    upd_time = Column(String(60),nullable=False,comment='更新時間描述')
    created_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP'),comment='建立時間')
