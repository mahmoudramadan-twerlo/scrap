# app/tasks/scraping_tasks.py
from celery import current_task
from app.core.celery_app import celery_app
from app.core.scraper.scraper import BugFixedScraper, ScrapingConfig, LoginConfig
from app.core.batch.batch_scraper import BatchScraper
from app.core.analyzer.website_analyzer import WebsiteAnalyzer
import logging
import json
import time
import os
import tempfile
import yaml
from datetime import datetime
from typing import Dict, Any
from app.services.redis_service import RedisService

logger = logging.getLogger(__name__)

def update_task_progress(task_id: str, progress_data: dict):
    """Helper function to update task progress via Redis pub/sub"""
    try:
        import redis
        r = redis.from_url(os.getenv('REDIS_URL', 'redis://localhost:6379/0'))
        
        message = {
            "task_id": task_id,
            "progress": progress_data,
            "timestamp": datetime.now().isoformat()
        }
        
        r.publish("task_updates", json.dumps(message))
        logger.debug(f"Published progress update for task {task_id}")
        
    except Exception as e:
        logger.error(f"Error publishing task progress: {e}")

@celery_app.task(bind=True, autoretry_for=(Exception,), retry_kwargs={'max_retries': 3, 'countdown': 60})
def scrape_website_task(self, config_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Celery task for scraping a website with WebSocket progress updates
    """
    task_id = self.request.id
    scraper = None
    
    try:
        # Notify start via WebSocket
        update_task_progress(task_id, {
            "status": "started",
            "progress": 0,
            "phase": "initialization",
            "message": "Initializing scraper..."
        })

        # Update Celery task state
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'initializing', 'progress': 0}
        )
        
        # Update Redis with initial status
        redis_service = RedisService()
        redis_service.set_task_status(task_id, {
            'task_id': task_id,
            'status': 'running',
            'progress': {'phase': 'initializing', 'progress': 0},
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat(),
            'config': config_data
        })
        
        # Create configuration objects
        login_config = None
        if config_data.get('login_config'):
            login_config = LoginConfig(**config_data['login_config'])
        
        # Remove login_config from main config and create ScrapingConfig
        config_dict = config_data.copy()
        config_dict.pop('login_config', None)
        
        scraping_config = ScrapingConfig(**config_dict)
        scraping_config.login_config = login_config or LoginConfig()
        
        # Notify configuration complete
        update_task_progress(task_id, {
            "status": "running",
            "progress": 10,
            "phase": "configuration",
            "message": f"Configuration created for {scraping_config.base_url}"
        })
        
        # Initialize scraper
        scraper = BugFixedScraper(scraping_config)
        
        # Update progress
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'scraping', 'progress': 20}
        )
        
        update_task_progress(task_id, {
            "status": "running",
            "progress": 20,
            "phase": "scraping",
            "message": "Starting web scraping...",
            "base_url": scraping_config.base_url,
            "max_pages": scraping_config.max_pages
        })
        
        # Start scraping with progress monitoring
        start_time = time.time()
        
        # Patch the scraper to send progress updates
        original_pages_scraped = scraper.pages_scraped
        
        def monitor_scraping_progress():
            """Monitor scraping progress and send updates"""
            while scraper.pages_scraped < scraping_config.max_pages:
                try:
                    current_pages = scraper.pages_scraped
                    if current_pages != original_pages_scraped:
                        progress_percent = min((current_pages / scraping_config.max_pages) * 80 + 20, 95)
                        
                        # Get current stats
                        stats = scraper.db.get_scraping_stats() if hasattr(scraper, 'db') else {}
                        
                        update_task_progress(task_id, {
                            "status": "running",
                            "progress": progress_percent,
                            "phase": "scraping",
                            "message": f"Scraped {current_pages} of {scraping_config.max_pages} pages",
                            "pages_completed": current_pages,
                            "total_pages": scraping_config.max_pages,
                            "pages_failed": stats.get('failed', 0),
                            "success_rate": stats.get('success_rate', 0)
                        })
                        
                        # Update Celery state
                        self.update_state(
                            state='PROGRESS',
                            meta={
                                'phase': 'scraping',
                                'progress': progress_percent,
                                'pages_completed': current_pages,
                                'total_pages': scraping_config.max_pages
                            }
                        )
                    
                    time.sleep(2)  # Check every 2 seconds
                    
                except Exception as e:
                    logger.error(f"Error monitoring progress: {e}")
                    break
        
        # Start monitoring in background (simple approach)
        import threading
        monitor_thread = threading.Thread(target=monitor_scraping_progress, daemon=True)
        monitor_thread.start()
        
        # Run the actual scraping
        scraper.scrape_website_with_enhancements()
        end_time = time.time()
        
        # Get final statistics
        stats = scraper.db.get_scraping_stats()
        
        # Notify near completion
        update_task_progress(task_id, {
            "status": "running",
            "progress": 95,
            "phase": "finalizing",
            "message": "Generating final report..."
        })
        
        # Cleanup
        scraper.cleanup()

        # Final success notification
        result = {
            'status': 'completed',
            'task_id': task_id,
            'pages_scraped': stats['completed'],
            'failed_urls': stats['failed'],
            'success_rate': stats['success_rate'],
            'total_size': stats['total_size'],
            'duration': end_time - start_time,
            'output_directory': str(scraper.output_dir),
            'completed_at': datetime.now().isoformat()
        }
        
        update_task_progress(task_id, {
            "status": "completed",
            "progress": 100,
            "phase": "finished",
            "message": f"Successfully scraped {stats['completed']} pages",
            "result": result
        })
        
        # Update Redis with final status
        redis_service.set_task_status(task_id, {
            'task_id': task_id,
            'status': 'completed',
            'progress': {'phase': 'finished', 'progress': 100},
            'result': result,
            'updated_at': datetime.now().isoformat()
        })
        
        return result
        
    except Exception as exc:
        # Log the error
        logger.error(f"Task {task_id} failed: {exc}", exc_info=True)

        # Notify failure via WebSocket
        update_task_progress(task_id, {
            "status": "failed",
            "error": str(exc),
            "phase": "error",
            "message": f"Scraping failed: {str(exc)}",
            "failed_at": datetime.now().isoformat()
        })
        
        # Update Redis with error status
        redis_service = RedisService()
        redis_service.set_task_status(task_id, {
            'task_id': task_id,
            'status': 'failed',
            'error': str(exc),
            'retry_count': self.request.retries,
            'max_retries': self.request.get('max_retries', 3),
            'updated_at': datetime.now().isoformat()
        })
        
        # Cleanup if scraper was created
        if scraper:
            try:
                scraper.cleanup()
            except Exception as cleanup_error:
                logger.error(f"Error during cleanup: {cleanup_error}")
        
        # Re-raise for Celery's retry mechanism
        raise self.retry(exc=exc)

@celery_app.task(bind=True)
def batch_scrape_websites_task(self, batch_config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Celery task for batch scraping multiple websites with WebSocket updates
    """
    task_id = self.request.id
    batch_config_path = None
    
    try:
        # Notify start
        update_task_progress(task_id, {
            "status": "started",
            "progress": 0,
            "phase": "initialization",
            "message": f"Starting batch scraping for {len(batch_config['websites'])} websites"
        })
        
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'initializing', 'progress': 0, 'websites_total': len(batch_config['websites'])}
        )
        
        # Create temporary batch config file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            yaml.dump(batch_config, f)
            batch_config_path = f.name
        
        # Initialize batch scraper
        batch_scraper = BatchScraper(batch_config_path)
        
        update_task_progress(task_id, {
            "status": "running",
            "progress": 20,
            "phase": "batch_scraping",
            "message": "Initialized batch scraper, starting websites..."
        })
        
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'batch_scraping', 'progress': 20}
        )
        
        # Run batch scraping with progress monitoring
        start_time = time.time()
        
        # Override the batch scraper's progress tracking
        original_results = []
        total_websites = len(batch_config['websites'])
        
        def monitor_batch_progress():
            """Monitor batch scraping progress"""
            while len(batch_scraper.results) < total_websites:
                try:
                    completed_count = len(batch_scraper.results)
                    if completed_count > len(original_results):
                        progress_percent = min((completed_count / total_websites) * 70 + 20, 90)
                        
                        successful = len([r for r in batch_scraper.results if r.get('status') == 'completed'])
                        failed = len([r for r in batch_scraper.results if r.get('status') == 'failed'])
                        
                        update_task_progress(task_id, {
                            "status": "running",
                            "progress": progress_percent,
                            "phase": "batch_scraping",
                            "message": f"Processed {completed_count} of {total_websites} websites",
                            "websites_completed": completed_count,
                            "websites_total": total_websites,
                            "websites_successful": successful,
                            "websites_failed": failed
                        })
                        
                        original_results.extend(batch_scraper.results[len(original_results):])
                    
                    time.sleep(3)  # Check every 3 seconds
                    
                except Exception as e:
                    logger.error(f"Error monitoring batch progress: {e}")
                    break
        
        # Start monitoring
        import threading
        monitor_thread = threading.Thread(target=monitor_batch_progress, daemon=True)
        monitor_thread.start()
        
        # Run the actual batch scraping
        batch_scraper.run_batch_scraping()
        end_time = time.time()
        
        # Get results
        results = batch_scraper.results
        
        update_task_progress(task_id, {
            "status": "running",
            "progress": 95,
            "phase": "finalizing",
            "message": "Generating batch report..."
        })
        
        # Prepare final result
        final_result = {
            'status': 'completed',
            'task_id': task_id,
            'websites_processed': len(results),
            'successful_websites': len([r for r in results if r.get('status') == 'completed']),
            'failed_websites': len([r for r in results if r.get('status') == 'failed']),
            'total_pages_scraped': sum(r.get('pages_scraped', 0) for r in results),
            'duration': end_time - start_time,
            'results': results,
            'completed_at': datetime.now().isoformat()
        }
        
        update_task_progress(task_id, {
            "status": "completed",
            "progress": 100,
            "phase": "finished",
            "message": f"Batch scraping completed: {final_result['successful_websites']} successful, {final_result['failed_websites']} failed",
            "result": final_result
        })
        
        return final_result
            
    except Exception as e:
        logger.error(f"Batch scraping task {task_id} failed: {e}", exc_info=True)
        
        update_task_progress(task_id, {
            "status": "failed",
            "error": str(e),
            "phase": "error",
            "message": f"Batch scraping failed: {str(e)}",
            "failed_at": datetime.now().isoformat()
        })
        
        self.update_state(
            state='FAILURE',
            meta={
                'phase': 'failed',
                'error': str(e),
                'failed_at': datetime.now().isoformat()
            }
        )
        
        raise e
        
    finally:
        # Clean up temporary file
        if batch_config_path and os.path.exists(batch_config_path):
            try:
                os.remove(batch_config_path)
            except Exception as cleanup_error:
                logger.error(f"Error removing temporary config file: {cleanup_error}")

@celery_app.task(bind=True)
def analyze_website_task(self, url: str) -> Dict[str, Any]:
    """
    Celery task for analyzing a website structure with WebSocket updates
    """
    task_id = self.request.id
    
    try:
        # Notify start
        update_task_progress(task_id, {
            "status": "started",
            "progress": 0,
            "phase": "initialization",
            "message": f"Starting analysis of {url}"
        })
        
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'analyzing', 'progress': 0, 'url': url}
        )
        
        # Initialize analyzer
        analyzer = WebsiteAnalyzer(url)
        
        update_task_progress(task_id, {
            "status": "running",
            "progress": 20,
            "phase": "analyzing",
            "message": "Fetching website content..."
        })
        
        # Perform analysis
        start_time = time.time()
        analysis_result = analyzer.analyze()
        end_time = time.time()
        
        if analysis_result:
            update_task_progress(task_id, {
                "status": "running",
                "progress": 80,
                "phase": "processing",
                "message": "Processing analysis results..."
            })
            
            # Prepare result
            result = {
                'status': 'completed',
                'task_id': task_id,
                'url': url,
                'analysis': analysis_result,
                'suggested_config': analysis_result.get('suggested_config', {}),
                'duration': end_time - start_time,
                'completed_at': datetime.now().isoformat()
            }
            
            update_task_progress(task_id, {
                "status": "completed",
                "progress": 100,
                "phase": "finished",
                "message": f"Analysis completed for {url}",
                "result": result
            })
            
            return result
        else:
            raise Exception("Failed to analyze website - no data returned")
            
    except Exception as e:
        logger.error(f"Website analysis task {task_id} failed: {e}", exc_info=True)
        
        update_task_progress(task_id, {
            "status": "failed",
            "error": str(e),
            "phase": "error",
            "message": f"Analysis failed: {str(e)}",
            "failed_at": datetime.now().isoformat()
        })
        
        self.update_state(
            state='FAILURE',
            meta={
                'phase': 'failed',
                'error': str(e),
                'url': url,
                'failed_at': datetime.now().isoformat()
            }
        )
        
        raise e

# Additional utility tasks for WebSocket testing

@celery_app.task(bind=True)
def test_websocket_task(self, duration: int = 30) -> Dict[str, Any]:
    """
    Test task that sends periodic updates via WebSocket for testing purposes
    """
    task_id = self.request.id
    
    try:
        update_task_progress(task_id, {
            "status": "started",
            "progress": 0,
            "phase": "initialization",
            "message": f"Starting test task (duration: {duration}s)"
        })
        
        start_time = time.time()
        
        for i in range(duration):
            progress = (i / duration) * 100
            
            update_task_progress(task_id, {
                "status": "running",
                "progress": progress,
                "phase": "testing",
                "message": f"Test progress: step {i+1} of {duration}",
                "current_step": i + 1,
                "total_steps": duration
            })
            
            self.update_state(
                state='PROGRESS',
                meta={
                    'phase': 'testing',
                    'progress': progress,
                    'current_step': i + 1,
                    'total_steps': duration
                }
            )
            
            time.sleep(1)
        
        end_time = time.time()
        
        result = {
            'status': 'completed',
            'task_id': task_id,
            'duration': end_time - start_time,
            'steps_completed': duration,
            'completed_at': datetime.now().isoformat()
        }
        
        update_task_progress(task_id, {
            "status": "completed",
            "progress": 100,
            "phase": "finished",
            "message": "Test task completed successfully",
            "result": result
        })
        
        return result
        
    except Exception as e:
        logger.error(f"Test task {task_id} failed: {e}")
        
        update_task_progress(task_id, {
            "status": "failed",
            "error": str(e),
            "phase": "error",
            "message": f"Test task failed: {str(e)}"
        })
        
        raise e

@celery_app.task
def cleanup_old_task_data():
    """
    Periodic task to clean up old task data from Redis
    """
    try:
        redis_service = RedisService()
        
        # Get all task statuses
        all_tasks = redis_service.get_all_task_statuses()
        
        # Clean up tasks older than 24 hours
        from datetime import timedelta
        cutoff_time = datetime.now() - timedelta(hours=24)
        
        cleaned_count = 0
        for task in all_tasks:
            try:
                created_at = datetime.fromisoformat(task.get('created_at', ''))
                if created_at < cutoff_time and task.get('status') in ['completed', 'failed']:
                    redis_service.delete_task_status(task['task_id'])
                    cleaned_count += 1
            except (ValueError, TypeError):
                # Invalid timestamp, skip
                continue
        
        logger.info(f"Cleaned up {cleaned_count} old task records")
        return {'cleaned_count': cleaned_count}
        
    except Exception as e:
        logger.error(f"Error cleaning up old task data: {e}")
        raise e