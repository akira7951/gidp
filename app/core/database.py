from urllib.parse import quote_plus
from sqlalchemy.ext.asyncio import create_async_engine,AsyncSession
from sqlalchemy.orm import sessionmaker,declarative_base

from app.core.config import(
    DB_HOST_WRITE,
    DB_HOST_READ,
    DB_PORT_WRITE,
    DB_PORT_READ,
    DB_USERNAME,
    DB_PASSWORD,
    DB_NAME
)

# 避免密碼如果是 P@ssword 會破壞 url 結構
encode_username = quote_plus(DB_USERNAME)
encode_password = quote_plus(DB_PASSWORD)

DATABASE_URL_WRITE: str = (
    f"mysql+aiomysql://{encode_username}:{encode_password}@{DB_HOST_WRITE}:{DB_PORT_WRITE}/{DB_NAME}"
)

DATABASE_URL_READ: str = (
    f"mysql+aiomysql://{encode_username}:{encode_password}@{DB_HOST_READ}:{DB_PORT_READ}/{DB_NAME}"
)

ENGINE_ARGS = {
    'echo': False,
    'future': True,
    'pool_pre_ping': True,# 自動偵測並踢除斷線的連線
    'pool_recycle': 1800,# 每30分鐘強制回收連線
    'pool_size': 20,# 連線池大小
    'max_overflow': 10,# 當 pool_size 滿了 允許額外建立臨時連線
    'pool_timeout': 30
}

engine_write = create_async_engine(DATABASE_URL_WRITE,**ENGINE_ARGS)
engine_read = create_async_engine(DATABASE_URL_READ,**ENGINE_ARGS)

AsyncSessionLocal = sessionmaker(
    bind=engine_write, # 預設綁定
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False
)

Base = declarative_base()

# 一般用途 dependency (CRUD)
async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise

# 讀取專用 Read-only dependency
async def get_read_db():
    async with AsyncSessionLocal(bind=engine_read) as session:
        try:
            yield session
        except Exception:
            raise
