from sqlalchemy import Column,Integer,DateTime,text,String
from app.core.database import Base

class CompanyXref(Base):
    __tablename__ = 'company_xref'
    __table__args__ = {
        'comment': 'S&P 和 VA cid mapping'
    }
    
    id = Column(Integer,primary_key=True,autoincrement=True)
    sp_cid = Column(Integer,index=True,comment='S&P company ID')
    va_cid = Column(Integer,index=True,comment='VA company ID')
    va_name = Column(String(100),nullable=True,comment='VA 企業名稱')
    va_status = Column(Integer,comment='VA 企業狀態 code')
    mapped_at = Column(DateTime,server_default=text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'),comment='記錄建立對照的時間')
