# app/api/routes/content.py
from fastapi import APIRouter, HTTPException, BackgroundTasks
from typing import Dict
import uuid
from datetime import datetime
import logging

# Import your existing modules
from app.core.processor.content_processor import ContentProcessor
from app.models.content import ContentProcessingRequest, SearchRequest
from app.models.responses import TaskResponse

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global storage for running tasks
running_tasks: Dict[str, Dict] = {}
task_results: Dict[str, Dict] = {}

# Create a router instead of app
router = APIRouter(
    prefix="content",  # Optional: add a prefix for all routes
    tags=["content"],  # Optional: add tags for documentation
    responses={404: {"description": "Not found"}},
)

@router.post("/process", response_model=TaskResponse)
async def process_content(
    request: ContentProcessingRequest,
    background_tasks: BackgroundTasks
):
    """Process scraped content (convert to markdown and/or build vector database)"""
    task_id = str(uuid.uuid4())
    
    # Initialize task tracking
    running_tasks[task_id] = {
        'task_id': task_id,
        'status': 'queued',
        'progress': {'phase': 'queued', 'action': request.action},
        'created_at': datetime.now().isoformat(),
        'updated_at': datetime.now().isoformat()
    }
    
    async def run_processing_task():
        try:
            processor = ContentProcessor()
            result = {}
            
            running_tasks[task_id]['status'] = 'running'
            running_tasks[task_id]['progress'] = {'phase': 'processing', 'action': request.action}
            
            if request.action == 'convert':
                result['converted_files'] = processor.convert_to_markdown(
                    request.input_dir, 
                    request.output_dir
                )
            elif request.action == 'vector-db':
                result['vector_chunks'] = processor.build_vector_database(
                    request.input_dir,
                    request.db_path,
                    request.embedding_model
                )
            elif request.action == 'pipeline':
                result = processor.process_content_pipeline(
                    request.input_dir,
                    request.output_dir,
                    request.db_path,
                    request.embedding_model
                )
            
            # Move to completed
            task_results[task_id] = running_tasks.pop(task_id)
            task_results[task_id]['status'] = 'completed'
            task_results[task_id]['result'] = result
            
        except Exception as e:
            task_results[task_id] = running_tasks.pop(task_id, {})
            task_results[task_id]['status'] = 'failed'
            task_results[task_id]['error'] = str(e)
    
    background_tasks.add_task(run_processing_task)
    
    return TaskResponse(
        task_id=task_id,
        status='queued',
        message=f'Content processing started: {request.action}',
        created_at=datetime.now().isoformat()
    )

@router.post("/search")
async def search_content(request: SearchRequest):
    """Search the vector database"""
    try:
        processor = ContentProcessor()
        results = processor.search_database(
            request.query,
            request.db_path,
            request.n_results,
            request.detailed
        )
        
        return {
            "status": "success",
            "query": request.query,
            "results": results['results']
        }
        
    except Exception as e:
        logger.error(f"Search failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
