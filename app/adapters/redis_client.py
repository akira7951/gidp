from typing import Optional
from redis import Redis as SyncRedis
from redis.asyncio import Redis as AsyncRedis
from app.core.config import REDIS_HOST,REDIS_PORT,REDIS_PASSWORD,REDIS_DB

class RedisClient:
    """
    Centralized Redis Adapter
    - Async client: FastAPI / asyncio
    - Sync client: RQ
    """
    
    _async_client: Optional[AsyncRedis] = None
    _sync_client: Optional[SyncRedis] = None
    
    @classmethod
    def get_async(cls)->AsyncRedis:
        """
        Async Redis client
        """
        if cls._async_client is None:
            cls._async_client = AsyncRedis(
                host=REDIS_HOST,
                port=REDIS_PORT,
                db=REDIS_DB,
                password=REDIS_PASSWORD,
                decode_responses=True,
                socket_timeout=5,
                socket_connect_timeout=5,
                retry_on_timeout=True,
                health_check_interval=30,
            )
        return cls._async_client
    
    @classmethod
    def get_sync(cls)->SyncRedis:
        """
        Sync Redis client (RQ workers)
        """
        if cls._sync_client is None:
            cls._sync_client = SyncRedis(
                host=REDIS_HOST,
                port=REDIS_PORT,
                db=REDIS_DB,
                password=REDIS_PASSWORD,
                socket_timeout=5,
                socket_connect_timeout=5,
                retry_on_timeout=True,
                health_check_interval=30,
            )
        return cls._sync_client
    
    @classmethod
    async def close_async(cls):
        if cls._async_client:
            await cls._async_client.close()
            cls._async_client = None
    
    @classmethod
    def close_sync(cls):
        if cls._sync_client:
            cls._sync_client.close()
            cls._sync_client = None
