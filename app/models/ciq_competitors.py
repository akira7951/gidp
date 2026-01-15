from sqlalchemy import Column,Integer
from sqlalchemy.orm import declarative_base

Base = declarative_base()

class CIQCompetitors(Base):
    __tablename__ = 'CIQCOMPETITORS'
    
    COMPETITORID = Column(Integer,primary_key=True)
    COMPANYID = Column(Integer)
    COMPETITORCOMPANYID = Column(Integer)
    
    class Config:
        orm_mode = True
