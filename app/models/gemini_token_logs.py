from sqlalchemy import Column,BIGINT,Integer,String,DateTime,FLOAT,text,Index
from app.core.database import Base

class GeminiTokenLogs(Base):
    __tablename__ = 'gemini_token_logs'
    __table_args__ = (
        Index('idx_service_name','service_name'),
        Index('idx_created_at','created_at'),
        {'comment': 'Gemini API Token 用量紀錄'}
    )
    
    id = Column(BIGINT,primary_key=True,autoincrement=True)
    service_name = Column(String(50),nullable=False,comment='呼叫來源服務 (tw_news / translate / transcript)')
    model_name = Column(String(50),nullable=False,comment='模型名稱')
    input_tokens = Column(Integer,nullable=False,server_default='0',comment='輸入 token 數')
    output_tokens = Column(Integer,nullable=False,server_default='0',comment='輸出 token 數')
    total_tokens = Column(Integer,nullable=False,server_default='0',comment='總 token 數')
    request_count = Column(Integer,nullable=False,server_default='1',comment='本次批次 API 呼叫次數')
    duration_seconds = Column(FLOAT,nullable=True,comment='批次耗時(sec)')
    created_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP'),comment='建立時間')
