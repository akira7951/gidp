from sqlalchemy import Column,Integer,String,DateTime,text
from app.core.database import Base

class UserAdmin(Base):
    __tablename__ = 'user_admin'
    __table__args__ = {
        'comment': '使用者帳號管理'
    }
    
    id = Column(Integer,primary_key=True,index=True,autoincrement=True)
    email = Column(String(200),nullable=False,unique=True,comment='使用者帳號')
    name = Column(String(60),comment='使用者名稱')
    password = Column(String(255),nullable=False,comment='使用者密碼')
    role_id = Column(Integer,nullable=True,comment='角色權限')
    is_active = Column(Integer,nullable=False,server_default=text('1'),comment='是否啟用')
    last_login = Column(DateTime,nullable=True,comment='最後登入時間')
    created_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP'),comment='建立時間')
    updated_at = Column(DateTime,nullable=False,server_default=text('CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP'),comment='更新時間')
