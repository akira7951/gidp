from sqlalchemy import Column,Integer,String
from sqlalchemy.orm import declarative_base

Base = declarative_base()

class CIQCompanyStatus(Base):
    __tablename__ = 'CIQCOMPANYSTATUSTYPE'
    
    COMPANYSTATUSTYPEID = Column(Integer,primary_key=True)
    COMPANYSTATUSTYPENAME = Column(String(100))
