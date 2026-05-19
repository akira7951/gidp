from sqlalchemy import(
    Column,Integer,String,Date,Text,DECIMAL,
    Enum,DateTime,BigInteger,func,Index
)
from app.core.database import Base
from app.utils.time import TimeService

class TranscriptList(Base):
    __tablename__ = 'transcript_list'
    __table_args__ = (
        Index('idx_stock_date','stock_code','earnings_call_date'),
        Index('idx_status_created','status','created_at'),
        {'comment': '影片上傳逐字稿'}
    )
    
    id = Column(Integer,primary_key=True,autoincrement=True)
    uuid = Column(String(36),nullable=False,unique=True,comment='UUID 對應 S3 文件名稱')
    stock_code = Column(String(20),nullable=True,comment='股票代號')
    earnings_call_date = Column(Date,nullable=True,comment='法說會日期')
    source_type = Column(Enum('upload','url','exclusive','crawler','import','manual'),nullable=False,comment='來源類型：上傳、網址、獨家、爬蟲、資料導入、手動新增')
    pdf_zh_file_name = Column(String(255),nullable=True,comment='中文 PDF 原始檔名')
    pdf_zh_file_type = Column(String(20),nullable=True,comment='中文附件格式 (pdf, pptx)')
    pdf_en_file_name = Column(String(255),nullable=True,comment='英文 PDF 原始檔名')
    pdf_en_file_type = Column(String(20),nullable=True,comment='英文附件格式 (pdf, pptx)')
    audio_file_name = Column(String(255),nullable=True,comment='原始檔名')
    audio_file_type = Column(String(20),nullable=True,comment='檔案格式 (mp3, mp4, wav, wma, aac, m4a)')
    audio_url = Column(String(800),nullable=True,comment='影片/音訊網址')
    file_size = Column(BigInteger,nullable=True,comment='檔案大小（bytes）')
    duration = Column(DECIMAL(11,3),nullable=True,comment='音訊/影片時長（秒）')
    status = Column(
        Enum('pending','processing','completed','failed'),
        nullable=False,server_default='pending',comment='處理狀態'
    )
    error_message = Column(Text,nullable=True,comment='錯誤訊息或處理結果說明')
    is_published = Column(Integer,nullable=False,server_default='0',comment='是否從 API 釋出 (0=否 1=是)')
    is_video_published = Column(Integer,nullable=False,server_default='0',comment='影片是否從 API 釋出 (0=否 1=是)')
    processing_started_at = Column(DateTime,nullable=True,comment='開始處理時間')
    processing_completed_at = Column(DateTime,nullable=True,comment='處理完成時間')
    created_by = Column(String(30),nullable=True,comment='建立者 (操作人員帳號或 System)')
    updated_by = Column(String(30),nullable=True,comment='最後修改者')
    created_at = Column(DateTime,nullable=False,default=TimeService.taipei_now,comment='建立時間')
    updated_at = Column(DateTime,nullable=False,default=TimeService.taipei_now,onupdate=TimeService.taipei_now,comment='更新時間')

class TranscriptPrompt(Base):
    __tablename__ = 'transcript_prompt'
    __table_args__ = {
        'comment': '逐字稿prompt'
    }
    
    id = Column(Integer,primary_key=True,autoincrement=True)
    step = Column(Integer,nullable=True,comment='步驟')
    prompt = Column(Text,nullable=True,comment='Prompt')
    updated_at = Column(DateTime,nullable=False,default=TimeService.taipei_now,onupdate=TimeService.taipei_now,comment='更新時間')
