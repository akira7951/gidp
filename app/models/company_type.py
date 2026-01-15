from sqlalchemy import Column,Integer,String
from app.core.database import Base

class CompanyType(Base):
    __tablename__ = 'company_type'
    __table__args__ = {
        'comment': '公司類別表'
    }
    
    id = Column(Integer,primary_key=True,index=True,autoincrement=True)
    type_id = Column(Integer,index=True,comment='狀態 ID')
    type_name = Column(String(100),comment='狀態名稱')
