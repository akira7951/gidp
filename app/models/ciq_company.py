from sqlalchemy import Column,Integer,String
from sqlalchemy.orm import declarative_base

Base = declarative_base()

class CIQCompany(Base):
    __tablename__ = 'CIQCOMPANY'
    
    COMPANYID = Column(Integer,primary_key=True)
    COMPANYNAME = Column(String(100))
    CITY = Column(String(100))
    COMPANYSTATUSTYPEID = Column(Integer)
    COMPANYTYPEID = Column(Integer)
    OFFICEFAXVALUE = Column(String(50))
    OFFICEPHONEVALUE = Column(String(50))
    OTHERPHONEVALUE = Column(String(50))
    SIMPLEINDUSTRYID = Column(Integer)
    STREETADDRESS = Column(String(200))
    STREETADDRESS2 = Column(String(200))
    STREETADDRESS3 = Column(String(200))
    STREETADDRESS4 = Column(String(200))
    COUNTRYID = Column(Integer)
    YEARFOUNDED = Column(Integer)
    MONTHFOUNDED = Column(Integer)
    DAYFOUNDED = Column(Integer)
    ZIPCODE = Column(String(50))
    WEBPAGE = Column(String(500))

    class Config:
        orm_mode = True
