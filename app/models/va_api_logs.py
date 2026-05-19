from sqlalchemy import Column,BIGINT,Integer,String,DateTime,FLOAT,text,TEXT
from app.core.database import Base

class VaApiLogs(Base):
    __tablename__ = 'va_api_logs'
    __table_args__ = {
        'comment': 'VA API 執行紀錄'
    }
    
    id = Column(BIGINT,primary_key=True,autoincrement=True)
    cid = Column(Integer,index=True,nullable=True,comment='S&P CID')
    va_cid = Column(Integer,index=True,nullable=True,comment='VA CID')
    endpoint = Column(String(100),nullable=False,comment='API Endpoint')
    status = Column(String(20),index=True,nullable=True,comment='執行狀態 (Success/Failed/Error)')
    error_message = Column(TEXT,nullable=True,comment='錯誤訊息')
    duration_seconds = Column(FLOAT,nullable=True,comment='執行耗時(sec)')
    total_items_retrieved = Column(Integer,nullable=True,comment='成功取得標的數量')
    start_time = Column(DateTime,nullable=True,server_default=text('CURRENT_TIMESTAMP'),comment='開始執行時間')
    end_time = Column(DateTime,nullable=True,comment='結束執行時間')
