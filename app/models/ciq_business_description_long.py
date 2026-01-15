from sqlalchemy import Column,Integer,String
from sqlalchemy.orm import declarative_base

Base = declarative_base()

class CIQBusinessDescriptionLong(Base):
    __tablename__ = 'CIQBUSINESSDESCRIPTIONLONG'
    
    COMPANYID = Column(Integer,primary_key=True,nullable=False)
    LONGBUSINESSDESCRIPTION = Column(String,nullable=False)

