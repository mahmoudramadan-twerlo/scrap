# app/api/routes/scraping.py
from fastapi import APIRouter, HTTPException, BackgroundTasks
from typing import List, Dict
import uuid
import os
import yaml
from datetime import datetime
import logging
import threading

# Import your existing modules
from app.core.scraper.scraper import BugFixedScraper, ScrapingConfig, LoginConfig
from app.core.batch.batch_scraper import BatchScraper
from app.models.responses import TaskResponse
from app.models.scraping import ScrapingConfigModel, TaskStatus, ScrapingConfigModel, BatchScrapingRequest

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Global storage for running tasks
task_lock = threading.Lock()
running_tasks: Dict[str, Dict] = {}
task_results: Dict[str, Dict] = {}

# Create a router instead of app
router = APIRouter(
    prefix="scraping",  # Optional: add a prefix for all routes
    tags=["scraping"],  # Optional: add tags for documentation
    responses={404: {"description": "Not found"}},
)

# Helper Functions
def create_scraping_config(config_model: ScrapingConfigModel) -> ScrapingConfig:
    """Convert Pydantic model to dataclass"""
    login_config = None
    if config_model.login_config:
        login_config = LoginConfig(**config_model.login_config.dict())
    
    config_dict = config_model.dict()
    config_dict['login_config'] = login_config
    
    return ScrapingConfig(**config_dict)

async def run_scraping_task(task_id: str, config: ScrapingConfig):
    """Run scraping task in background - thread safe"""
    try:
        with task_lock:
            if task_id in running_tasks:
                running_tasks[task_id]['status'] = 'running'
                running_tasks[task_id]['progress'] = {'phase': 'initializing'}
        
        scraper = BugFixedScraper(config)
        
        # Update progress
        with task_lock:
            if task_id in running_tasks:
                running_tasks[task_id]['progress'] = {'phase': 'scraping', 'pages': 0}
        
        # Run scraper
        scraper.scrape_website_with_enhancements()
        
        # Get final stats
        stats = scraper.db.get_scraping_stats()
        
        with task_lock:
            if task_id in running_tasks:
                # Move to completed tasks
                task_results[task_id] = running_tasks.pop(task_id)
                task_results[task_id]['status'] = 'completed'
                task_results[task_id]['result'] = {
                    'pages_scraped': stats['completed'],
                    'failed_urls': stats['failed'],
                    'success_rate': stats['success_rate'],
                    'output_directory': str(scraper.output_dir)
                }
                task_results[task_id]['updated_at'] = datetime.now().isoformat()
        
        scraper.cleanup()
        
    except Exception as e:
        logger.error(f"Scraping task {task_id} failed: {e}")
        with task_lock:
            if task_id in running_tasks:
                task_results[task_id] = running_tasks.pop(task_id, {})
            else:
                task_results[task_id] = {
                    'task_id': task_id,
                    'status': 'failed',
                    'created_at': datetime.now().isoformat(),
                    'progress': {'phase': 'failed'}
                }
            
            task_results[task_id]['status'] = 'failed'
            task_results[task_id]['error'] = str(e)
            task_results[task_id]['updated_at'] = datetime.now().isoformat()

def get_task_status(task_id: str) -> TaskStatus:
    """Get status of a running task"""
    with task_lock:
        if task_id in running_tasks:
            task = running_tasks[task_id]
            return TaskStatus(**task)
        elif task_id in task_results:
            task = task_results[task_id]
            return TaskStatus(**task)
        else:
            raise HTTPException(status_code=404, detail="Task not found")

@router.post("", response_model=TaskResponse)
async def start_scraping(
    config: ScrapingConfigModel,
    background_tasks: BackgroundTasks
):
    """Start a new web scraping task"""
    task_id = str(uuid.uuid4())
    
    # Convert to internal config
    scraping_config = create_scraping_config(config)
    
    # Initialize task tracking
    running_tasks[task_id] = {
        'task_id': task_id,
        'status': 'queued',
        'progress': {'phase': 'queued'},
        'created_at': datetime.now().isoformat(),
        'updated_at': datetime.now().isoformat()
    }
    
    # Start background task
    background_tasks.add_task(run_scraping_task, task_id, scraping_config)
    
    return TaskResponse(
        task_id=task_id,
        status='queued',
        message=f'Scraping task started for {config.base_url}',
        created_at=datetime.now().isoformat()
    )

@router.post("/batch", response_model=TaskResponse)
async def start_batch_scraping(
    request: BatchScrapingRequest,
    background_tasks: BackgroundTasks
):
    """Start batch scraping for multiple websites"""
    task_id = str(uuid.uuid4())
    
    # Create batch configuration
    batch_config = {
        'max_concurrent': request.max_concurrent,
        'websites': []
    }
    
    for i, website in enumerate(request.websites):
        website_config = website.dict()
        website_config['name'] = f"Website_{i+1}"
        batch_config['websites'].append(website_config)
    
    # Save batch config temporarily
    batch_config_path = f"temp_batch_{task_id}.yaml"
    with open(batch_config_path, 'w') as f:
        yaml.dump(batch_config, f)
    
    # Initialize task tracking
    running_tasks[task_id] = {
        'task_id': task_id,
        'status': 'queued',
        'progress': {'phase': 'queued', 'websites': len(request.websites)},
        'created_at': datetime.now().isoformat(),
        'updated_at': datetime.now().isoformat()
    }
    
    async def run_batch_task():
        try:
            batch_scraper = BatchScraper(batch_config_path)
            batch_scraper.run_batch_scraping()
            
            # Move to completed
            task_results[task_id] = running_tasks.pop(task_id)
            task_results[task_id]['status'] = 'completed'
            task_results[task_id]['result'] = {'websites_processed': len(request.websites)}
            
            # Cleanup temp file
            os.remove(batch_config_path)
            
        except Exception as e:
            task_results[task_id] = running_tasks.pop(task_id, {})
            task_results[task_id]['status'] = 'failed'
            task_results[task_id]['error'] = str(e)
            if os.path.exists(batch_config_path):
                os.remove(batch_config_path)
    
    background_tasks.add_task(run_batch_task)
    
    return TaskResponse(
        task_id=task_id,
        status='queued',
        message=f'Batch scraping started for {len(request.websites)} websites',
        created_at=datetime.now().isoformat()
    )

@router.get("/tasks/{task_id}", response_model=TaskStatus)
async def get_task_status_endpoint(task_id: str):
    """Get the status of a scraping task"""
    return get_task_status(task_id)

@router.get("/tasks", response_model=List[TaskStatus])
async def list_tasks():
    """List all tasks (running and completed)"""
    all_tasks = []
    
    for task in running_tasks.values():
        all_tasks.append(TaskStatus(**task))
    
    for task in task_results.values():
        all_tasks.append(TaskStatus(**task))
    
    return sorted(all_tasks, key=lambda x: x.created_at, reverse=True)

@router.delete("/tasks/{task_id}")
async def cancel_task(task_id: str):
    """Cancel a running task or remove completed task"""
    if task_id in running_tasks:
        task = running_tasks.pop(task_id)
        return {"message": f"Task {task_id} cancelled", "task": task}
    elif task_id in task_results:
        task = task_results.pop(task_id)
        return {"message": f"Task {task_id} removed", "task": task}
    else:
        raise HTTPException(status_code=404, detail="Task not found")
