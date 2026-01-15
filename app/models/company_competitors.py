from sqlalchemy import Column,Integer,DateTime,text
from app.core.database import Base

class CompanyCompetitor(Base):
    __tablename__ = 'company_competitors'
    __table__args__ = {
        'comment': '公司競爭者'
    }
    
    id = Column(Integer,primary_key=True,index=True,autoincrement=True)
    source_id = Column(Integer,index=True,comment='來源競爭者主鍵 COMPETITORID')
    company_id = Column(Integer,index=True,nullable=False,comment='公司 ID')
    competitor_id = Column(Integer,nullable=False,comment='競爭者 ID')
    created_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP'),comment='建立時間')
    updated_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'),comment='更新時間')
