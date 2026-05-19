from sqlalchemy import Column,Integer,String,DateTime,FLOAT,text,TEXT
from app.core.database import Base

class JobExecutionLogs(Base):
    __tablename__ = 'job_execution_logs'
    __table_args__ = {
        'comment': '自動化紀錄'
    }
    
    id = Column(Integer,primary_key=True,autoincrement=True)
    job_name = Column(String(100),index=True,nullable=False,comment='運行的程式')
    status = Column(String(20),index=True,nullable=True,comment='執行狀態')
    system_info = Column(TEXT,nullable=True,comment='系統資源狀態(CPU/RAM)')
    error_message = Column(TEXT,nullable=True,comment='錯誤訊息')
    duration_seconds = Column(FLOAT,nullable=True,comment='執行耗時(sec)')
    start_time = Column(DateTime,nullable=True,server_default=text('CURRENT_TIMESTAMP'),comment='開始執行時間')
    end_time = Column(DateTime,nullable=True,comment='結束執行時間')
