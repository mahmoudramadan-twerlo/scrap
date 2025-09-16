# app/services/redis_service.py
import redis
import json
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
import pickle
from app.config import settings

logger = logging.getLogger(__name__)

class RedisService:
    """Redis service for caching and task management"""
    
    def __init__(self):
        try:
            self.redis_client = redis.from_url(settings.redis_url, decode_responses=True)
            # Test connection
            self.redis_client.ping()
            logger.info("Redis connection established")
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {e}")
            self.redis_client = None
    
    def is_connected(self) -> bool:
        """Check if Redis is connected"""
        try:
            if self.redis_client:
                self.redis_client.ping()
                return True
        except:
            pass
        return False
    
    def set_cache(self, key: str, value: Any, expire: int = 3600) -> bool:
        """Set cache with expiration"""
        if not self.is_connected():
            return False
        
        try:
            serialized_value = json.dumps(value, default=str)
            self.redis_client.setex(key, expire, serialized_value)
            return True
        except Exception as e:
            logger.error(f"Error setting cache {key}: {e}")
            return False
    
    def get_cache(self, key: str) -> Optional[Any]:
        """Get cached value"""
        if not self.is_connected():
            return None
        
        try:
            value = self.redis_client.get(key)
            if value:
                return json.loads(value)
        except Exception as e:
            logger.error(f"Error getting cache {key}: {e}")
        return None
    
    def delete_cache(self, key: str) -> bool:
        """Delete cached value"""
        if not self.is_connected():
            return False
        
        try:
            return bool(self.redis_client.delete(key))
        except Exception as e:
            logger.error(f"Error deleting cache {key}: {e}")
            return False
    
    def set_task_status(self, task_id: str, status: Dict[str, Any], expire: int = 86400) -> bool:
        """Set task status in Redis"""
        return self.set_cache(f"task_status:{task_id}", status, expire)
    
    def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
        """Get task status from Redis"""
        return self.get_cache(f"task_status:{task_id}")
    
    def delete_task_status(self, task_id: str) -> bool:
        """Delete task status from Redis"""
        return self.delete_cache(f"task_status:{task_id}")
    
    def get_all_task_statuses(self) -> List[Dict[str, Any]]:
        """Get all task statuses"""
        if not self.is_connected():
            return []
        
        try:
            keys = self.redis_client.keys("task_status:*")
            statuses = []
            for key in keys:
                status = self.get_cache(key)
                if status:
                    statuses.append(status)
            return statuses
        except Exception as e:
            logger.error(f"Error getting all task statuses: {e}")
            return []
    
    def increment_counter(self, key: str, amount: int = 1, expire: int = 3600) -> int:
        """Increment counter with expiration"""
        if not self.is_connected():
            return 0
        
        try:
            pipeline = self.redis_client.pipeline()
            pipeline.incr(key, amount)
            pipeline.expire(key, expire)
            result = pipeline.execute()
            return result[0]
        except Exception as e:
            logger.error(f"Error incrementing counter {key}: {e}")
            return 0
    
    def get_counter(self, key: str) -> int:
        """Get counter value"""
        if not self.is_connected():
            return 0
        
        try:
            value = self.redis_client.get(key)
            return int(value) if value else 0
        except Exception as e:
            logger.error(f"Error getting counter {key}: {e}")
            return 0
    
    def add_to_queue(self, queue_name: str, item: Any) -> bool:
        """Add item to queue"""
        if not self.is_connected():
            return False
        
        try:
            serialized_item = json.dumps(item, default=str)
            self.redis_client.lpush(queue_name, serialized_item)
            return True
        except Exception as e:
            logger.error(f"Error adding to queue {queue_name}: {e}")
            return False
    
    def get_from_queue(self, queue_name: str, timeout: int = 0) -> Optional[Any]:
        """Get item from queue (blocking or non-blocking)"""
        if not self.is_connected():
            return None
        
        try:
            if timeout > 0:
                result = self.redis_client.brpop(queue_name, timeout=timeout)
                if result:
                    return json.loads(result[1])
            else:
                result = self.redis_client.rpop(queue_name)
                if result:
                    return json.loads(result)
        except Exception as e:
            logger.error(f"Error getting from queue {queue_name}: {e}")
        return None
    
    def get_queue_length(self, queue_name: str) -> int:
        """Get queue length"""
        if not self.is_connected():
            return 0
        
        try:
            return self.redis_client.llen(queue_name)
        except Exception as e:
            logger.error(f"Error getting queue length {queue_name}: {e}")
            return 0