# app/tasks/__init__.py
"""
Celery tasks for web scraping and content processing
"""

# Import all tasks to ensure they're registered with Celery
from .scraping_tasks import (
    scrape_website_task,
    batch_scrape_websites_task,
    analyze_website_task
)

from .content_tasks import (
    convert_to_markdown_task,
    build_vector_database_task,
    process_content_pipeline_task,
    search_vector_database_task
)

from .analysis_tasks import (
    generate_quick_config_task,
    get_database_stats_task
)

__all__ = [
    # Scraping tasks
    'scrape_website_task',
    'batch_scrape_websites_task', 
    'analyze_website_task',
    
    # Content tasks
    'convert_to_markdown_task',
    'build_vector_database_task',
    'process_content_pipeline_task', 
    'search_vector_database_task',
    
    # Analysis tasks
    'generate_quick_config_task',
    'get_database_stats_task'
]