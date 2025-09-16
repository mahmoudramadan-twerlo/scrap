# app/tasks/scraping_tasks.py
from celery import current_task
from app.core.celery_app import celery_app
from app.core.scraper.scraper import BugFixedScraper, ScrapingConfig, LoginConfig
from app.core.batch.batch_scraper import BatchScraper
import logging
import json
import time
from datetime import datetime
from typing import Dict, Any

logger = logging.getLogger(__name__)

# @celery_app.task(bind=True, name='scrape_website')
@celery_app.task(bind=True, autoretry_for=(Exception,), retry_kwargs={'max_retries': 3, 'countdown': 60})
def scrape_website_task(self, config_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Celery task for scraping a website
    """
    task_id = self.request.id
    
    try:
        # Update task state
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'initializing', 'progress': 0}
        )
        
        # Create configuration objects
        login_config = None
        if config_data.get('login_config'):
            login_config = LoginConfig(**config_data['login_config'])
        
        # Remove login_config from main config and create ScrapingConfig
        config_dict = config_data.copy()
        config_dict.pop('login_config', None)
        
        scraping_config = ScrapingConfig(**config_dict)
        scraping_config.login_config = login_config or LoginConfig()
        
        # Initialize scraper
        scraper = BugFixedScraper(scraping_config)
        
        # Update progress
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'scraping', 'progress': 10}
        )
        
        # Start scraping
        start_time = time.time()
        scraper.scrape_website_with_enhancements()
        end_time = time.time()
        
        # Get final statistics
        stats = scraper.db.get_scraping_stats()
        
        # Cleanup
        scraper.cleanup()
        
        # Return success result
        return {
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
        
    except Exception as exc:
        # Log the error
        logger.error(f"Task {self.request.id} failed: {exc}")
        
        # Update Redis with error status
        from app.services.redis_service import RedisService
        redis_service = RedisService()
        
        redis_service.set_task_status(self.request.id, {
            'task_id': self.request.id,
            'status': 'failed',
            'error': str(exc),
            'retry_count': self.request.retries,
            'updated_at': datetime.now().isoformat()
        })
        
        # Re-raise for Celery's retry mechanism
        raise self.retry(exc=exc)

@celery_app.task(bind=True, name='batch_scrape_websites')
def batch_scrape_websites_task(self, batch_config: Dict[str, Any]) -> Dict[str, Any]:
    """
    Celery task for batch scraping multiple websites
    """
    task_id = self.request.id
    
    try:
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'initializing', 'progress': 0, 'websites_total': len(batch_config['websites'])}
        )
        
        # Create temporary batch config file
        import tempfile
        import yaml
        import os
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            yaml.dump(batch_config, f)
            batch_config_path = f.name
        
        try:
            # Initialize batch scraper
            batch_scraper = BatchScraper(batch_config_path)
            
            self.update_state(
                state='PROGRESS',
                meta={'phase': 'batch_scraping', 'progress': 20}
            )
            
            # Run batch scraping
            start_time = time.time()
            batch_scraper.run_batch_scraping()
            end_time = time.time()
            
            # Get results
            results = batch_scraper.results
            
            return {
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
            
        finally:
            # Clean up temporary file
            if os.path.exists(batch_config_path):
                os.remove(batch_config_path)
        
    except Exception as e:
        logger.error(f"Batch scraping task {task_id} failed: {e}")
        
        self.update_state(
            state='FAILURE',
            meta={
                'phase': 'failed',
                'error': str(e),
                'failed_at': datetime.now().isoformat()
            }
        )
        
        raise e

@celery_app.task(bind=True, name='analyze_website')
def analyze_website_task(self, url: str) -> Dict[str, Any]:
    """
    Celery task for analyzing website structure
    """
    task_id = self.request.id
    
    try:
        from app.core.analyzer.website_analyzer import WebsiteAnalyzer
        
        self.update_state(
            state='PROGRESS',
            meta={'phase': 'analyzing', 'progress': 30}
        )
        
        # Initialize analyzer
        analyzer = WebsiteAnalyzer(url)
        
        # Run analysis
        start_time = time.time()
        analysis = analyzer.analyze()
        end_time = time.time()
        
        if analysis:
            return {
                'status': 'completed',
                'task_id': task_id,
                'url': url,
                'analysis': analysis,
                'suggested_config': analysis.get('suggested_config', {}),
                'duration': end_time - start_time,
                'completed_at': datetime.now().isoformat()
            }
        else:
            raise Exception("Analysis failed to produce results")
            
    except Exception as e:
        logger.error(f"Website analysis task {task_id} failed: {e}")
        
        self.update_state(
            state='FAILURE',
            meta={
                'phase': 'failed',
                'error': str(e),
                'failed_at': datetime.now().isoformat()
            }
        )
        
        raise e