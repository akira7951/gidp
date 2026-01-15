from typing import Any,Optional
from redis.asyncio import Redis
from app.adapters.redis_client import RedisClient

class RedisHelper:
    """lightweight redis utility with lazy singleton client"""

    _redis: Optional[Redis] = None

    @classmethod
    def _get_client(cls)->Redis:
        """Lazy init Redis client"""
        if cls._redis is None:
            cls._redis = RedisClient.get_async()
        return cls._redis
    
    @classmethod
    async def get(cls,key: str,decode: bool=True)->Optional[Any]:
        client = cls._get_client()
        value = await client.get(key)
        
        if not value:
            return None
        if decode and not isinstance(value,str):
            return value.decode('utf-8')
        
        return value
    
    @classmethod
    async def set(cls,key: str,value: Any,ex: Optional[int]=None):
        client = cls._get_client()
        if not isinstance(value,str):
            value = str(value)
        await client.set(key,value,ex=ex)
    
    @classmethod
    async def delete(cls,key: str):
        client = cls._get_client()
        await client.delete(key)
    
    @classmethod
    async def exists(cls, key: str)->bool:
        client = cls._get_client()
        return bool(await client.exists(key))

