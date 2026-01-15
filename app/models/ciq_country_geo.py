from sqlalchemy import Column,Integer,String
from sqlalchemy.orm import declarative_base

Base = declarative_base()

class CIQCountrGEO(Base):
    __tablename__ = 'CIQCOUNTRYGEO'
    
    COUNTRYID = Column(Integer,primary_key=True)
    COUNTRY = Column(String(50))
    ISOCOUNTRY2 = Column(String(2))
    ISOCOUNTRY3 = Column(String(3))
    REGIONID = Column(Integer)
    REGION = Column(String(100))

    class Config:
        orm_mode = True
