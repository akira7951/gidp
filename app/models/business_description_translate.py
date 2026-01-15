from sqlalchemy import Column,Integer,text,DateTime
from app.core.database import Base

class BusinessDescriptionTranslate(Base):
    __tablename__ = 'business_description_translate'
    __table_args__ = (
        {'comment': '公司介紹翻譯排程名單'}
    )
    
    id = Column(Integer,primary_key=True,autoincrement=True)
    cid = Column(Integer,index=True,nullable=False,comment='公司 ID')
    is_modified = Column(Integer,comment='公司簡修改 0=false, 1=true')
    created_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP'),comment='建立時間')
    updated_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'),comment='更新時間')
