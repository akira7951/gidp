from sqlalchemy import Column,Integer,String
from app.core.database import Base

class SimpleIndustry(Base):
    __tablename__ = 'simple_industry'
    __table__args__ = {
        'comment': '產業'
    }
    
    id = Column(Integer,primary_key=True,autoincrement=True)
    ind_id = Column(Integer,index=True,nullable=False,comment='產業 ID')
    ind_desc = Column(String(150),nullable=False,comment='產業描述')
