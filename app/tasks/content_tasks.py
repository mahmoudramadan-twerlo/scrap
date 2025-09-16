# app/tasks/content_tasks.py
from app.core.celery_app import celery_app
from app.core.processor.content_processor import ContentProcessor
import logging
import time
from datetime import datetime
from typing import Dict, Any

logger = logging.getLogger(__name__)

@celery_app.task(bind=True, name='convert_to_markdown')
def convert_to_markdown_task(self, input_dir: str, output_dir: str = "markdown_output") -> Dict[str, Any]:
    """
    Celery task for converting HTML/JSON to markdown
    """
    task_id = self.request.id
    
    try:
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'initializing', 'progress': 10}
        )
        
        # Initialize processor
        processor = ContentProcessor()
        
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'converting', 'progress': 30}
        )
        
        # Run conversion
        start_time = time.time()
        converted_count = processor.convert_to_markdown(input_dir, output_dir)
        end_time = time.time()
        
        return {
            'status': 'completed',
            'task_id': task_id,
            'input_dir': input_dir,
            'output_dir': output_dir,
            'converted_files': converted_count,
            'duration': end_time - start_time,
            'completed_at': datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Markdown conversion task {task_id} failed: {e}")
        
        self.update_state(
            state='FAILURE',
            meta={
                'phase': 'failed',
                'error': str(e),
                'failed_at': datetime.now().isoformat()
            }
        )
        
        raise e

@celery_app.task(bind=True, name='build_vector_database')
def build_vector_database_task(self, input_dir: str, db_path: str = "vector_db", 
                               embedding_model: str = "all-MiniLM-L6-v2") -> Dict[str, Any]:
    """
    Celery task for building vector database
    """
    task_id = self.request.id
    
    try:
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'initializing', 'progress': 10}
        )
        
        # Initialize processor
        processor = ContentProcessor()
        
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'building_database', 'progress': 30}
        )
        
        # Build vector database
        start_time = time.time()
        chunk_count = processor.build_vector_database(input_dir, db_path, embedding_model)
        end_time = time.time()
        
        return {
            'status': 'completed',
            'task_id': task_id,
            'input_dir': input_dir,
            'db_path': db_path,
            'embedding_model': embedding_model,
            'vector_chunks': chunk_count,
            'duration': end_time - start_time,
            'completed_at': datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Vector database task {task_id} failed: {e}")
        
        self.update_state(
            state='FAILURE',
            meta={
                'phase': 'failed',
                'error': str(e),
                'failed_at': datetime.now().isoformat()
            }
        )
        
        raise e

@celery_app.task(bind=True, name='process_content_pipeline')
def process_content_pipeline_task(self, input_dir: str, output_dir: str = "markdown_output",
                                  db_path: str = "vector_db", 
                                  embedding_model: str = "all-MiniLM-L6-v2") -> Dict[str, Any]:
    """
    Celery task for complete content processing pipeline
    """
    task_id = self.request.id
    
    try:
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'initializing', 'progress': 5}
        )
        
        # Initialize processor
        processor = ContentProcessor()
        
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'pipeline_processing', 'progress': 20}
        )
        
        # Run complete pipeline
        start_time = time.time()
        result = processor.process_content_pipeline(input_dir, output_dir, db_path, embedding_model)
        end_time = time.time()
        
        return {
            'status': 'completed',
            'task_id': task_id,
            'input_dir': input_dir,
            'output_dir': output_dir,
            'db_path': db_path,
            'embedding_model': embedding_model,
            'converted_files': result['converted_files'],
            'vector_chunks': result['vector_chunks'],
            'duration': end_time - start_time,
            'completed_at': datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Content pipeline task {task_id} failed: {e}")
        
        self.update_state(
            state='FAILURE',
            meta={
                'phase': 'failed',
                'error': str(e),
                'failed_at': datetime.now().isoformat()
            }
        )
        
        raise e

@celery_app.task(bind=True, name='search_vector_database')
def search_vector_database_task(self, query: str, db_path: str = "vector_db", 
                                n_results: int = 5, detailed: bool = False) -> Dict[str, Any]:
    """
    Celery task for searching vector database
    """
    task_id = self.request.id
    
    try:
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'searching', 'progress': 50}
        )
        
        # Initialize processor
        processor = ContentProcessor()
        
        # Search database
        start_time = time.time()
        results = processor.search_database(query, db_path, n_results, detailed)
        end_time = time.time()
        
        return {
            'status': 'completed',
            'task_id': task_id,
            'query': query,
            'db_path': db_path,
            'n_results': n_results,
            'results': results['results'],
            'duration': end_time - start_time,
            'completed_at': datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error(f"Vector search task {task_id} failed: {e}")
        
        self.update_state(
            state='FAILURE',
            meta={
                'phase': 'failed',
                'error': str(e),
                'failed_at': datetime.now().isoformat()
            }
        )
        
        raise e