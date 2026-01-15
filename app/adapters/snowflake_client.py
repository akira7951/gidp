from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.engine import Engine

from app.core.config import(
    SNOWFLAKE_USER,SNOWFLAKE_PASSWORD,SNOWFLAKE_ACCOUNT,
    SNOWFLAKE_WAREHOUSE,SNOWFLAKE_DATABASE,SNOWFLAKE_SCHEMA
)

class SnowflakeORMClient:    
    def __init__(self):
        self.url = (
            f'snowflake://{SNOWFLAKE_USER}:{SNOWFLAKE_PASSWORD}@{SNOWFLAKE_ACCOUNT}/'
            f'{SNOWFLAKE_DATABASE}/{SNOWFLAKE_SCHEMA}?warehouse={SNOWFLAKE_WAREHOUSE}'
        )
        self._create_engine()
        
    def _create_engine(self):
        self.engine = create_engine(
            self.url,
            pool_pre_ping=True, # 保持開啟 斷線時自動重連
            pool_size=5,
            max_overflow=10,
            pool_recycle=3600, # 每小時自動回收連線
            connect_args={
                'client_session_keep_alive': True,
                'login_timeout': 60,
                'network_timeout': 600,
                'socket_timeout': 600,
                'arrow_result_format': True # 如果對cpu負擔太大可以關掉
            }
        )
        self.SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine,
        )
    
    def get_session(self):
        try:
            return self.SessionLocal()
        except SQLAlchemyError:
            self._create_engine()
            return self.SessionLocal()
    

snowflake_client = SnowflakeORMClient()

def get_sf_db():
    """
    fastapi dependency: for normal api router (Session based)
    """
    db = snowflake_client.get_session()
    try:
        yield db
    finally:
        db.close()

def get_sf_engine()->Engine:
    """
    fastapi dependency: for heavy ETL jobs (Engine based)
    """
    return snowflake_client.engine
