from sqlalchemy import Column,Integer,String
from sqlalchemy.orm import declarative_base

Base = declarative_base()

class CIQSimpleIndustry(Base):
    __tablename__ = 'CIQSIMPLEINDUSTRY'
    
    SIMPLEINDUSTRYID = Column(Integer,primary_key=True)
    SIMPLEINDUSTRYDESCRIPTION = Column(String(100))
    
    class Config:
        orm_mode = True
