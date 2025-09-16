# app/api/routes/scraping.py
from fastapi import APIRouter, HTTPException, Depends
from typing import List, Dict, Optional
import uuid
from datetime import datetime
import logging
import os

# Import Celery tasks
from app.tasks.scraping_tasks import scrape_website_task, batch_scrape_websites_task, analyze_website_task
from app.tasks.analysis_tasks import generate_quick_config_task
from app.services.redis_service import RedisService
from app.models.scraping import (
    ScrapingConfigModel, 
    BatchScrapingRequest, 
    AnalysisRequest, 
    QuickConfigRequest,
    TaskStatus
)
from app.models.responses import TaskResponse
from celery.result import AsyncResult
from app.core.celery_app import celery_app

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create router
router = APIRouter(
    prefix="/scraping",
    tags=["scraping"],
    responses={404: {"description": "Not found"}},
)

# Dependency to get Redis service
def get_redis_service():
    return RedisService()

@router.post("/", response_model=TaskResponse)
async def start_scraping(
    config: ScrapingConfigModel,
    redis_service: RedisService = Depends(get_redis_service)
):
    """Start a new web scraping task using Celery"""
    try:
        # Convert Pydantic model to dict
        config_dict = config.dict()
        
        # Submit task to Celery
        task = scrape_website_task.delay(config_dict)
        task_id = task.id
        
        # Store initial task status in Redis
        task_status = {
            'task_id': task_id,
            'status': 'queued',
            'progress': {'phase': 'queued', 'progress': 0},
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat(),
            'config': config_dict
        }
        
        redis_service.set_task_status(task_id, task_status)
        
        return TaskResponse(
            task_id=task_id,
            status='queued',
            message=f'Scraping task started for {config.base_url}',
            created_at=datetime.now().isoformat()
        )
        
    except Exception as e:
        logger.error(f"Error starting scraping task: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/batch", response_model=TaskResponse)
async def start_batch_scraping(
    request: BatchScrapingRequest,
    redis_service: RedisService = Depends(get_redis_service)
):
    """Start batch scraping for multiple websites using Celery"""
    try:
        # Create batch configuration
        batch_config = {
            'max_concurrent': request.max_concurrent,
            'websites': [website.dict() for website in request.websites]
        }
        
        # Submit task to Celery
        task = batch_scrape_websites_task.delay(batch_config)
        task_id = task.id
        
        # Store initial task status in Redis
        task_status = {
            'task_id': task_id,
            'status': 'queued',
            'progress': {'phase': 'queued', 'websites': len(request.websites)},
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat(),
            'config': batch_config
        }
        
        redis_service.set_task_status(task_id, task_status)
        
        return TaskResponse(
            task_id=task_id,
            status='queued',
            message=f'Batch scraping started for {len(request.websites)} websites',
            created_at=datetime.now().isoformat()
        )
        
    except Exception as e:
        logger.error(f"Error starting batch scraping task: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/tasks/{task_id}")
async def get_task_status(
    task_id: str,
    redis_service: RedisService = Depends(get_redis_service)
):
    """Get the status of a scraping task"""
    try:
        # Try to get from Redis first (faster)
        task_status = redis_service.get_task_status(task_id)
        
        if not task_status:
            # Fallback to Celery result
            result = AsyncResult(task_id, app=celery_app)
            
            if result.state == 'PENDING':
                raise HTTPException(status_code=404, detail="Task not found")
            
            task_status = {
                'task_id': task_id,
                'status': result.state.lower(),
                'progress': result.info if isinstance(result.info, dict) else {},
                'result': result.result if result.successful() else None,
                'error': str(result.info) if result.failed() else None,
                'created_at': '',
                'updated_at': datetime.now().isoformat()
            }
        
        # Update Redis cache with latest Celery state
        celery_result = AsyncResult(task_id, app=celery_app)
        if celery_result.state != 'PENDING':
            task_status['status'] = celery_result.state.lower()
            if celery_result.state == 'PROGRESS':
                task_status['progress'] = celery_result.info
            elif celery_result.successful():
                task_status['result'] = celery_result.result
                task_status['status'] = 'completed'
            elif celery_result.failed():
                task_status['error'] = str(celery_result.info)
                task_status['status'] = 'failed'
            
            task_status['updated_at'] = datetime.now().isoformat()
            redis_service.set_task_status(task_id, task_status)
        
        return task_status
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting task status {task_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/tasks")
async def list_tasks(
    limit: int = 50,
    status_filter: Optional[str] = None,
    redis_service: RedisService = Depends(get_redis_service)
):
    """List all tasks with optional filtering"""
    try:
        tasks = redis_service.get_all_task_statuses()
        
        # Filter by status if provided
        if status_filter:
            tasks = [task for task in tasks if task.get('status') == status_filter.lower()]
        
        # Sort by created_at descending and limit
        sorted_tasks = sorted(
            tasks, 
            key=lambda x: x.get('created_at', ''), 
            reverse=True
        )[:limit]
        
        return {
            "tasks": sorted_tasks, 
            "total": len(sorted_tasks),
            "filter": status_filter
        }
        
    except Exception as e:
        logger.error(f"Error listing tasks: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/tasks/{task_id}")
async def cancel_task(
    task_id: str,
    redis_service: RedisService = Depends(get_redis_service)
):
    """Cancel a running task"""
    try:
        # Get current task status
        task_status = redis_service.get_task_status(task_id)
        
        if not task_status:
            raise HTTPException(status_code=404, detail="Task not found")
        
        # Check if task can be cancelled
        if task_status.get('status') in ['completed', 'failed']:
            return {"message": f"Task {task_id} already {task_status['status']}", "task_id": task_id}
        
        # Revoke Celery task
        celery_app.control.revoke(task_id, terminate=True)
        
        # Update status in Redis
        task_status['status'] = 'cancelled'
        task_status['updated_at'] = datetime.now().isoformat()
        redis_service.set_task_status(task_id, task_status)
        
        return {"message": f"Task {task_id} cancelled", "task_id": task_id}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error cancelling task {task_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/analyze", response_model=TaskResponse)
async def analyze_website(
    request: AnalysisRequest,
    redis_service: RedisService = Depends(get_redis_service)
):
    """Analyze a website structure using Celery"""
    try:
        # Submit task to Celery
        task = analyze_website_task.delay(request.url)
        task_id = task.id
        
        # Store initial task status in Redis
        task_status = {
            'task_id': task_id,
            'status': 'queued',
            'progress': {'phase': 'queued', 'progress': 0},
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat(),
            'url': request.url
        }
        
        redis_service.set_task_status(task_id, task_status)
        
        return TaskResponse(
            task_id=task_id,
            status='queued',
            message=f'Website analysis started for {request.url}',
            created_at=datetime.now().isoformat()
        )
        
    except Exception as e:
        logger.error(f"Error starting analysis task: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/quick-config", response_model=TaskResponse)
async def generate_quick_configuration(
    request: QuickConfigRequest,
    redis_service: RedisService = Depends(get_redis_service)
):
    """Generate a quick configuration for common website types"""
    try:
        # Submit task to Celery
        task = generate_quick_config_task.delay(
            request.url,
            request.website_type,
            request.max_pages,
            request.use_login
        )
        task_id = task.id
        
        # Store initial task status in Redis
        task_status = {
            'task_id': task_id,
            'status': 'queued',
            'progress': {'phase': 'queued', 'progress': 0},
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat(),
            'request': request.dict()
        }
        
        redis_service.set_task_status(task_id, task_status)
        
        return TaskResponse(
            task_id=task_id,
            status='queued',
            message=f'Quick configuration generation started for {request.url}',
            created_at=datetime.now().isoformat()
        )
        
    except Exception as e:
        logger.error(f"Error starting quick config task: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/stats")
async def get_scraping_stats(
    redis_service: RedisService = Depends(get_redis_service)
):
    """Get overall scraping statistics"""
    try:
        # Get all tasks from Redis
        all_tasks = redis_service.get_all_task_statuses()
        
        # Calculate statistics
        total_tasks = len(all_tasks)
        completed_tasks = len([t for t in all_tasks if t.get('status') == 'completed'])
        failed_tasks = len([t for t in all_tasks if t.get('status') == 'failed'])
        running_tasks = len([t for t in all_tasks if t.get('status') in ['running', 'progress']])
        queued_tasks = len([t for t in all_tasks if t.get('status') == 'queued'])
        
        # Calculate success rate
        processed_tasks = completed_tasks + failed_tasks
        success_rate = (completed_tasks / processed_tasks * 100) if processed_tasks > 0 else 0
        
        # Get total pages scraped
        total_pages = sum(
            t.get('result', {}).get('pages_scraped', 0) 
            for t in all_tasks 
            if t.get('status') == 'completed'
        )
        
        return {
            'total_tasks': total_tasks,
            'completed_tasks': completed_tasks,
            'failed_tasks': failed_tasks,
            'running_tasks': running_tasks,
            'queued_tasks': queued_tasks,
            'success_rate': round(success_rate, 2),
            'total_pages_scraped': total_pages,
            'last_updated': datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error getting scraping stats: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/tasks/{task_id}/restart")
async def restart_failed_task(
    task_id: str,
    redis_service: RedisService = Depends(get_redis_service)
):
    """Restart a failed task with the same configuration"""
    try:
        # Get original task status
        original_task = redis_service.get_task_status(task_id)
        
        if not original_task:
            raise HTTPException(status_code=404, detail="Original task not found")
        
        if original_task.get('status') != 'failed':
            raise HTTPException(
                status_code=400, 
                detail=f"Task is not in failed state (current: {original_task.get('status')})"
            )
        
        # Get original configuration
        config = original_task.get('config')
        if not config:
            raise HTTPException(status_code=400, detail="Original task configuration not found")
        
        # Submit new task with same configuration
        if 'websites' in config:  # Batch task
            new_task = batch_scrape_websites_task.delay(config)
        else:  # Single scraping task
            new_task = scrape_website_task.delay(config)
        
        new_task_id = new_task.id
        
        # Store new task status
        new_task_status = {
            'task_id': new_task_id,
            'status': 'queued',
            'progress': {'phase': 'queued', 'progress': 0},
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat(),
            'config': config,
            'restarted_from': task_id
        }
        
        redis_service.set_task_status(new_task_id, new_task_status)
        
        return {
            'original_task_id': task_id,
            'new_task_id': new_task_id,
            'status': 'queued',
            'message': 'Task restarted successfully'
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error restarting task {task_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/queue/status")
async def get_queue_status():
    """Get Celery queue status and worker information"""
    try:
        # Get active tasks
        inspect = celery_app.control.inspect()
        
        active_tasks = inspect.active()
        scheduled_tasks = inspect.scheduled()
        reserved_tasks = inspect.reserved()
        
        # Get queue lengths (if using Redis broker)
        try:
            from app.services.redis_service import RedisService
            redis_service = RedisService()
            
            queue_info = {
                'scraping': redis_service.get_queue_length('scraping'),
                'content': redis_service.get_queue_length('content'),
                'analysis': redis_service.get_queue_length('analysis'),
                'celery': redis_service.get_queue_length('celery')  # default queue
            }
        except:
            queue_info = {}
        
        return {
            'active_tasks': active_tasks or {},
            'scheduled_tasks': scheduled_tasks or {},
            'reserved_tasks': reserved_tasks or {},
            'queue_lengths': queue_info,
            'timestamp': datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error getting queue status: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/tasks/{task_id}/priority")
async def change_task_priority(
    task_id: str,
    priority: int,
    redis_service: RedisService = Depends(get_redis_service)
):
    """Change task priority (for queued tasks only)"""
    try:
        # Get current task status
        task_status = redis_service.get_task_status(task_id)
        
        if not task_status:
            raise HTTPException(status_code=404, detail="Task not found")
        
        if task_status.get('status') != 'queued':
            raise HTTPException(
                status_code=400, 
                detail=f"Cannot change priority of {task_status.get('status')} task"
            )
        
        # Update priority in task status
        task_status['priority'] = priority
        task_status['updated_at'] = datetime.now().isoformat()
        
        redis_service.set_task_status(task_id, task_status)
        
        return {
            'task_id': task_id,
            'new_priority': priority,
            'message': 'Task priority updated'
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error changing task priority {task_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    