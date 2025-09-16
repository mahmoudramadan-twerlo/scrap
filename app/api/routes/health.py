# app/api/routes/health.py
from fastapi import APIRouter, status
# from app.core.scraper.database import ScrapingDatabase
from datetime import datetime
router = APIRouter()

@router.get("/health")
async def health_check():
    health_status = {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "checks": {}
    }
    
    # Check Redis
    try:
        from app.services.redis_service import RedisService
        redis_service = RedisService()
        if redis_service.is_connected():
            health_status["checks"]["redis"] = "ok"
        else:
            health_status["checks"]["redis"] = "failed"
            health_status["status"] = "unhealthy"
    except Exception as e:
        health_status["checks"]["redis"] = f"error: {str(e)}"
        health_status["status"] = "unhealthy"
    
    # Check Celery workers
    try:
        from app.core.celery_app import celery_app
        inspect = celery_app.control.inspect()
        stats = inspect.stats()
        if stats:
            health_status["checks"]["celery"] = "ok"
        else:
            health_status["checks"]["celery"] = "no_workers"
            health_status["status"] = "degraded"
    except Exception as e:
        health_status["checks"]["celery"] = f"error: {str(e)}"
        health_status["status"] = "unhealthy"
    
    return health_status