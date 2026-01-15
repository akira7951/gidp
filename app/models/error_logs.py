from sqlalchemy import Column,Integer,BigInteger,String,DateTime,text,TEXT
from app.core.database import Base

class ErrorLogs(Base):
    __tablename__ = 'error_logs'
    __table_args__ = {
        'comment': '錯誤紀錄'
    }
    
    id = Column(BigInteger,primary_key=True,autoincrement=True)
    error_code = Column(Integer,nullable=False,comment='系統定義錯誤代碼')
    error_type = Column(String(100),nullable=False,comment='Exception 類型')
    message = Column(TEXT,nullable=False,comment='錯誤簡述')
    stack_trace = Column(TEXT,nullable=True,comment='完整 stack trace')
    service_name = Column(String(40),nullable=False,comment='服務名稱 (api/admin/worker)')
    file_name = Column(String(60),nullable=True,comment='錯誤檔案')
    function_name = Column(String(60),nullable=True,comment='函式名稱')
    line_number = Column(Integer,nullable=True,comment='錯誤行數')
    environment = Column(String(20),index=True,nullable=False, comment='執行環境 (local/staging/prod)')
    created_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP'),comment='建立時間')
