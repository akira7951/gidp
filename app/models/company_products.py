from sqlalchemy import Column,Integer,String,DateTime,text,UniqueConstraint
from sqlalchemy.dialects.mysql import MEDIUMTEXT
from app.core.database import Base

class CompanyProduct(Base):
    __tablename__ = 'company_products'
    __table_args__ = (
        UniqueConstraint('company_id','product_id',name='uk_company_product'),
        {
            'comment': '公司產品'
        }
    )
    
    id = Column(Integer,primary_key=True,index=True,autoincrement=True)
    company_id = Column(Integer,index=True,unique=True,nullable=False,comment='公司ID')
    product_id = Column(Integer,index=True,unique=True,nullable=False,comment='產品 ID')
    product_name = Column(String(200),nullable=True,comment='產品名稱')
    product_desp = Column(MEDIUMTEXT,nullable=True,comment='產品描述')
    current_flag = Column(Integer,nullable=False)
    created_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP'),comment='建立時間')
    updated_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'),comment='更新時間')
