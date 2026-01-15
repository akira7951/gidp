from sqlalchemy import Column,Integer,String,DateTime,CHAR,text
from app.core.database import Base

class Exchange(Base):
    __tablename__ = 'exchange'
    __table__args__ = {
        'comment': '交易中心資料'
    }
    
    id = Column(Integer,primary_key=True,index=True,autoincrement=True)
    exchange_id = Column(Integer,nullable=True,index=True,comment='證交所ID')
    exchange_name = Column(String(80),nullable=True,comment='證交所名稱')
    symbol = Column(String(20),nullable=True,comment='證交所代號')
    iso_alpha3 = Column(CHAR(3),index=True,nullable=True,comment='ISO-3166-1 國家代碼')
    currency = Column(String(10),nullable=True,comment='使用幣值')
    created_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP'),comment='建立時間')
    updated_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'),comment='更新時間')
