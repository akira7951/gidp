from sqlalchemy import Column,Integer,String,text
from app.core.database import Base

class PermissionRole(Base):
    __tablename__ = 'permission_role'
    
    id = Column(Integer,primary_key=True,autoincrement=True)
    role_id = Column(Integer,nullable=False,unique=True,comment='角色 ID')
    role_name = Column(String(50),nullable=False,comment='角色名稱')
    description = Column(String(200),nullable=True,comment='角色描述')

class PermissionFeature(Base):
    __tablename__ = 'permission_feature'
    
    id = Column(Integer,primary_key=True,autoincrement=True)
    feature_key = Column(String(50),nullable=False,unique=True,comment='功能代碼')
    parent_key = Column(String(50),nullable=True,comment='父層代碼')
    feature_name = Column(String(100),nullable=False,comment='功能名稱')
    sort_order = Column(Integer,nullable=False,server_default=text('0'),comment='排序')

class PermissionSetting(Base):
    __tablename__ = 'permission_setting'
    
    id = Column(Integer,primary_key=True,autoincrement=True)
    role_id = Column(Integer,nullable=False,comment='角色 ID')
    feature_key = Column(String(50),nullable=False,comment='功能代碼')
