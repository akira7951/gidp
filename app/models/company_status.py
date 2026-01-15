from sqlalchemy import Column,Integer,String
from app.core.database import Base

class CompanyStatus(Base):
    __tablename__ = 'company_status'
    __table__args__ = {
        'comment': '公司狀態表'
    }
    
    id = Column(Integer,primary_key=True,index=True,autoincrement=True)
    status_id = Column(Integer,index=True,comment='狀態 ID')
    status_name = Column(String(100),comment='狀態名稱')
