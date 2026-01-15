from sqlalchemy import Column,Integer,Index,DateTime,String
from sqlalchemy.dialects.mysql import LONGTEXT
from app.core.database import Base

class BusinessDescriptionLong(Base):
    __tablename__ = 'business_description_long'
    __table_args__ = (
        Index('idx_company_id','company_id'),
        {'comment': '公司介紹-long'}
    )
    
    id = Column(Integer,primary_key=True,index=True,autoincrement=True)
    company_id = Column(Integer,nullable=False,unique=True,comment='公司 ID')
    description = Column(LONGTEXT,nullable=False,comment='公司介紹')
    description_md5 = Column(String(32),nullable=False,comment='原文 MD5')
    description_zh = Column(LONGTEXT,nullable=True,comment='公司介紹-中文翻譯快取')
    last_translated_at = Column(DateTime,nullable=True,comment='最後翻譯時間')
