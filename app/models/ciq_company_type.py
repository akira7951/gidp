from sqlalchemy import Column,Integer,String
from sqlalchemy.orm import declarative_base

Base = declarative_base()

class CIQCompanyType(Base):
    __tablename__ = 'CIQCOMPANYTYPE'
    
    COMPANYTYPEID = Column(Integer,primary_key=True)
    COMPANYTYPENAME = Column(String(100))
