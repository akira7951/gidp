from sqlalchemy import Column,Integer,String
from sqlalchemy.orm import declarative_base

Base = declarative_base()

class CIQProduct(Base):
    __tablename__ = 'CIQPRODUCT'
    
    COMPANYID = Column(Integer,primary_key=True)
    CURRENTFLAG = Column(Integer)
    PRODUCTDESCRIPTION = Column(String(255))
    PRODUCTID = Column(Integer,primary_key=True)
    PRODUCTNAME = Column(String(100))
    PRODUCTSOURCETYPEID = Column(Integer)
    SOURCEIDENTIFIER = Column(String(60))
    
    class Config:
        orm_mode = True
