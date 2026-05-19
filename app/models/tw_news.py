from sqlalchemy import Column,BigInteger,String,Text,DateTime,Index
from app.core.database import Base

class TwNews(Base):
    __tablename__ = 'tw_news'
    __table_args__ = (
        Index('idx_pub_time','pub_time'),
        {'comment': '台灣財經新聞'}
    )
    
    id = Column(BigInteger,primary_key=True,autoincrement=True)
    source_code = Column(String(20),nullable=True,comment='媒體代碼')
    source_name = Column(String(30),nullable=True,comment='媒體名稱')
    title = Column(String(500),nullable=True,comment='標題')
    url = Column(String(500),nullable=True,unique=True,comment='文章連結')
    pub_time = Column(DateTime,nullable=True,comment='發佈時間')
    summary = Column(Text,nullable=True,comment='摘要')
    company_matched = Column(String(500),nullable=True,comment='公司名稱（Gemini 提取，逗號分隔。NULL=未處理，-=無公司）')
    crawled_at = Column(DateTime,nullable=False,comment='爬取時間')