from sqlalchemy import Column,Integer,String,DateTime,CHAR,text
from app.core.database import Base

class Country(Base):
    __tablename__ = 'country'
    __table__args__ = {
        'comment': '全世界國家列表'
    }
    
    id = Column(Integer,primary_key=True,index=True,autoincrement=True)
    country_id = Column(Integer,index=True,nullable=True,comment='snowflake 國家 ID')
    iso_alpha3 = Column(CHAR(3),index=True,nullable=True,comment='ISO-3166-1 國家代碼')
    name_en = Column(String(50),nullable=True,comment='國家名稱(英文)')
    name_zh = Column(String(50),nullable=True,comment='國家名稱(中文)')
    snp_code = Column(String(10),nullable=True,server_default=None,comment='S&P code')
    va_code = Column(String(10),nullable=True,server_default=None,comment='Visible Alpha API code')
    region_id = Column(Integer,nullable=True,comment='區域')
    region = Column(String(50),nullable=True,comment='區域 ID')
    created_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP'),comment='建立時間')
    updated_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'),comment='更新時間')
