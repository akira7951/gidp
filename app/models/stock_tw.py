from sqlalchemy import Column,Integer,String,Date,DateTime,SmallInteger,text
from app.core.database import Base

class StockTW(Base):
    __tablename__ = 'stock_tw'
    __table__args__ = {
        'comment': '台灣上市上櫃證券代號'
    }
    
    id = Column(Integer,primary_key=True,autoincrement=True)
    stock_code = Column(String(30),index=True,comment='有價證券代號')
    stock_name = Column(String(50),comment='有價證券名稱')
    isin_code = Column(String(50),comment='國際證券辨識號碼(ISIN Code)')
    listing_date = Column(Date,comment='上市日、上市日、公開發行日(when market_segment=1)')
    market_segment = Column(SmallInteger,comment='市場別 (新創=1, 上市=2, 上櫃=4, 興櫃=5)')
    industry = Column(String(20),nullable=True,comment='產業名稱')
    cfi_code = Column(String(30),nullable=True,comment='CFICode')
    created_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP'),comment='建立時間')
    updated_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'),comment='更新時間')
