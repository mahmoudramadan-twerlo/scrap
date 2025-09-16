@echo off
REM start_dev.bat - Windows development startup script

echo Starting FastAPI Web Scraper with Redis and Celery...

REM Set environment variables
set PYTHONPATH=%PYTHONPATH%;%CD%
set REDIS_URL=redis://localhost:6379/0

REM Check if Redis is installed and running
redis-cli ping >nul 2>&1
if %errorlevel% neq 0 (
    echo Redis is not running. Please start Redis server first.
    echo Download Redis from: https://github.com/microsoftarchive/redis/releases
    pause
    exit /b 1
)

REM Start Celery worker in new window
echo Starting Celery worker...
start "Celery Worker" cmd /k "celery -A app.core.celery_app worker --loglevel=info --concurrency=2"

REM Wait a moment for worker to start
timeout /t 3 >nul

REM Optional: Start Flower for monitoring in new window
echo Starting Flower monitoring...
start "Flower Monitor" cmd /k "celery -A app.core.celery_app flower --port=5555"

REM Start FastAPI application
echo Starting FastAPI application...
cd app
python main.py

pause