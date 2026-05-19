from sqlalchemy import Column,Integer,String
from app.core.database import Base

class VAStatus(Base):
    __tablename__ = 'va_status'
    __table__args__ = {
        'comment': 'VA 企業狀態'
    }
    
    id = Column(Integer,primary_key=True,index=True,autoincrement=True)
    code = Column(Integer,index=True,nullable=False,comment='VA 企業狀態 code')
    status = Column(String(40),nullable=False,comment='VA 企業狀態描述')
