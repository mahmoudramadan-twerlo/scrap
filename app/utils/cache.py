# app/utils/cache.py
import hashlib
import json
from functools import wraps
from app.services.redis_service import RedisService

def cache_response(expire: int = 300):
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            redis_service = RedisService()
            
            # Create cache key
            cache_key = f"cache:{func.__name__}:{hashlib.md5(str(args + tuple(kwargs.items())).encode()).hexdigest()}"
            
            # Try to get from cache
            cached_result = redis_service.get_cache(cache_key)
            if cached_result:
                return cached_result
            
            # Execute function
            result = await func(*args, **kwargs)
            
            # Cache result
            redis_service.set_cache(cache_key, result, expire)
            
            return result
        return wrapper
    return decorator