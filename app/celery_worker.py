# celery_worker.py - Script to start Celery worker
import os
import sys
from pathlib import Path

# Add the app directory to Python path
app_dir = Path(__file__).parent / "app"
sys.path.insert(0, str(app_dir))

from app.core.celery_app import celery_app

if __name__ == '__main__':
    # Start Celery worker
    celery_app.start()