from sqlalchemy import Column,Integer,String,DateTime,text
from app.core.database import Base

class Tickers(Base):
    __tablename__ = 'tickers'
    __table__args__ = {
        'comment': '交易所 Ticker'
    }
    
    id = Column(Integer,primary_key=True,index=True,autoincrement=True)
    company_id = Column(Integer,index=True,nullable=True,comment='公司ID')
    ticker_symbol = Column(String(50),nullable=True,comment='股票代號')
    exchange_symbol = Column(String(50),nullable=True,comment='證交所代號')
    country_id = Column(Integer,nullable=True,comment='證交所國家ID')
    trading_item_id = Column(Integer,unique=True,nullable=False,comment='Snowflake 來源 ID')
    created_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP'),comment='建立時間')
    updated_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'),comment='更新時間')
