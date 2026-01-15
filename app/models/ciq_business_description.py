from sqlalchemy import Column,Integer,String
from sqlalchemy.orm import declarative_base

Base = declarative_base()

class CIQBusinessDescription(Base):
    __tablename__ = 'CIQBUSINESSDESCRIPTION'
    
    COMPANYID = Column(Integer,primary_key=True,nullable=False)
    BUSINESSDESCRIPTION = Column(String,nullable=False)
