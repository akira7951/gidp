from sqlalchemy import Column,Integer,String,Date,DateTime,text,JSON,BigInteger
from app.core.database import Base

class Company(Base):
    __tablename__ = 'company'
    __table__args__ = {
        'comment': '公司基本資訊'
    }
    
    id = Column(BigInteger,primary_key=True,autoincrement=True)
    company_id = Column(Integer,nullable=False,unique=True,index=True,comment='公司 ID')
    company_name = Column(String(100),nullable=False,comment='公司名稱')
    city = Column(String(100),nullable=True,comment='城市')
    status = Column(Integer,nullable=True,comment='公司狀態')
    type = Column(Integer,nullable=True,comment='公司類型')
    fax = Column(String(50),nullable=True,comment='公司傳真')
    phone = Column(String(50),nullable=True,comment='公司電話')
    zip_code = Column(String(50),nullable=True,comment='ZIP code')
    addr = Column(JSON,nullable=True,comment='公司地址')
    founded = Column(Date,nullable=True,comment='公司成立時間')
    webpage = Column(String(500),nullable=True,comment='網站')
    country_id = Column(Integer,nullable=True,index=True,comment='國家 ID')
    industry_id = Column(Integer,nullable=True,index=True,comment='產業 ID')
    created_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP'),comment='建立時間')
    updated_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'),comment='更新時間')
