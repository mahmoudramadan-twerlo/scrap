# app/core/celery_app.py
from celery import Celery
import os
from app.config import settings

# Redis URL configuration
REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')

# Create Celery instance
celery_app = Celery(
    "web_scraper",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=[
        'app.tasks.scraping_tasks',
        'app.tasks.content_tasks',
        'app.tasks.analysis_tasks'
    ]
)

# Celery configuration
celery_app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    task_track_started=True,
    task_time_limit=30 * 60,  # 30 minutes
    task_soft_time_limit=25 * 60,  # 25 minutes
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=1000,
    result_expires=3600,  # 1 hour
    broker_connection_retry_on_startup=True,
)

# Optional: Configure task routing
celery_app.conf.task_routes = {
    'app.tasks.scraping_tasks.*': {'queue': 'scraping'},
    'app.tasks.content_tasks.*': {'queue': 'content'},
    'app.tasks.analysis_tasks.*': {'queue': 'analysis'},
}