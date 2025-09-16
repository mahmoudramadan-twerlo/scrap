# app/api/routes/content.py 
from fastapi import APIRouter, HTTPException, Depends
from typing import Dict
import logging
from datetime import datetime

# Import Celery tasks
from app.tasks.content_tasks import (
    convert_to_markdown_task,
    build_vector_database_task, 
    process_content_pipeline_task,
    search_vector_database_task
)
from app.services.redis_service import RedisService
from app.models.content import ContentProcessingRequest, SearchRequest
from app.models.responses import TaskResponse
from app.core.processor.content_processor import ContentProcessor

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create router
router = APIRouter(
    prefix="/content",
    tags=["content"],
    responses={404: {"description": "Not found"}},
)

# Dependency to get Redis service
def get_redis_service():
    return RedisService()

@router.post("/process", response_model=TaskResponse)
async def process_content(
    request: ContentProcessingRequest,
    redis_service: RedisService = Depends(get_redis_service)
):
    """Process scraped content using Celery (convert to markdown and/or build vector database)"""
    try:
        # Submit appropriate task based on action
        if request.action == 'convert':
            task = convert_to_markdown_task.delay(request.input_dir, request.output_dir)
        elif request.action == 'vector-db':
            task = build_vector_database_task.delay(
                request.input_dir, 
                request.db_path, 
                request.embedding_model
            )
        elif request.action == 'pipeline':
            task = process_content_pipeline_task.delay(
                request.input_dir,
                request.output_dir,
                request.db_path,
                request.embedding_model
            )
        else:
            raise HTTPException(status_code=400, detail=f"Invalid action: {request.action}")
        
        task_id = task.id
        
        # Store initial task status in Redis
        task_status = {
            'task_id': task_id,
            'status': 'queued',
            'progress': {'phase': 'queued', 'action': request.action},
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat(),
            'request': request.dict()
        }
        
        redis_service.set_task_status(task_id, task_status)
        
        return TaskResponse(
            task_id=task_id,
            status='queued',
            message=f'Content processing started: {request.action}',
            created_at=datetime.now().isoformat()
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error starting content processing task: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/search")
async def search_content(
    request: SearchRequest,
    redis_service: RedisService = Depends(get_redis_service)
):
    """Search the vector database - can be sync or async"""
    try:
        # For search, we can offer both sync and async options
        # Check if user wants async processing (for large searches)
        use_async = request.n_results > 10 or request.detailed
        
        if use_async:
            # Submit as Celery task for large/detailed searches
            task = search_vector_database_task.delay(
                request.query,
                request.db_path,
                request.n_results,
                request.detailed
            )
            
            task_id = task.id
            
            # Store initial task status in Redis
            task_status = {
                'task_id': task_id,
                'status': 'queued',
                'progress': {'phase': 'queued', 'action': 'search'},
                'created_at': datetime.now().isoformat(),
                'updated_at': datetime.now().isoformat(),
                'request': request.dict()
            }
            
            redis_service.set_task_status(task_id, task_status)
            
            return {
                "async": True,
                "task_id": task_id,
                "message": "Search submitted as background task",
                "status_url": f"/api/content/search/status/{task_id}"
            }
        else:
            # Process synchronously for small searches
            processor = ContentProcessor()
            results = processor.search_database(
                request.query,
                request.db_path,
                request.n_results,
                request.detailed
            )
            
            return {
                "async": False,
                "status": "completed",
                "query": request.query,
                "results": results['results']
            }
        
    except Exception as e:
        logger.error(f"Search failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/search/status/{task_id}")
async def get_search_status(
    task_id: str,
    redis_service: RedisService = Depends(get_redis_service)
):
    """Get status of async search task"""
    try:
        from celery.result import AsyncResult
        from app.core.celery_app import celery_app
        
        # Get from Redis first
        task_status = redis_service.get_task_status(task_id)
        
        if not task_status:
            # Fallback to Celery result
            result = AsyncResult(task_id, app=celery_app)
            
            if result.state == 'PENDING':
                raise HTTPException(status_code=404, detail="Search task not found")
            
            task_status = {
                'task_id': task_id,
                'status': result.state.lower(),
                'result': result.result if result.successful() else None,
                'error': str(result.info) if result.failed() else None
            }
        
        return task_status
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting search status {task_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))