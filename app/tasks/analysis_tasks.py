# app/tasks/analysis_tasks.py
from app.core.celery_app import celery_app
from app.core.analyzer.website_analyzer import WebsiteAnalyzer
from app.quick_config import generate_quick_config
import logging
import time
from datetime import datetime
from typing import Dict, Any

logger = logging.getLogger(__name__)

@celery_app.task(bind=True, name='generate_quick_config')
def generate_quick_config_task(self, url: str, website_type: str = "general", 
                               max_pages: int = 100, use_login: bool = False) -> Dict[str, Any]:
    """
    Celery task for generating quick configuration
    """
    task_id = self.request.id
    
    try:
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'generating_config', 'progress': 50}
        )
        
        # Generate configuration
        start_time = time.time()
        config = generate_quick_config(url, website_type, max_pages, use_login)
        end_time = time.time()
        
        return {
            'status': 'completed',
            'task_id': task_id,
            'url': url,
            'website_type': website_type,
            'max_pages': max_pages,
            'use_login': use_login,
            'config': config,
            'duration': end_time - start_time,
            'completed_at': datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Quick config generation task {task_id} failed: {e}")
        
        self.update_state(
            state='FAILURE',
            meta={
                'phase': 'failed',
                'error': str(e),
                'failed_at': datetime.now().isoformat()
            }
        )
        
        raise e

@celery_app.task(bind=True, name='get_database_stats')
def get_database_stats_task(self, db_path: str = "vector_db") -> Dict[str, Any]:
    """
    Celery task for getting database statistics
    """
    task_id = self.request.id
    
    try:
        from app.core.processor.content_processor import ContentProcessor
        
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'getting_stats', 'progress': 50}
        )
        
        # Get stats
        start_time = time.time()
        processor = ContentProcessor()
        stats = processor.get_database_stats(db_path)
        end_time = time.time()
        
        return {
            'status': 'completed',
            'task_id': task_id,
            'db_path': db_path,
            'stats': stats,
            'duration': end_time - start_time,
            'completed_at': datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Database stats task {task_id} failed: {e}")
        
        self.update_state(
            state='FAILURE',
            meta={
                'phase': 'failed',
                'error': str(e),
                'failed_at': datetime.now().isoformat()
            }
        )
        
        raise e