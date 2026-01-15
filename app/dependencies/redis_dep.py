from app.adapters.redis_client import RedisClient

async def get_redis():
    client = RedisClient.get_async()
    try:
        yield client
    finally:
        pass
