#!/bin/bash
# start_dev.sh - Development startup script

echo "Starting FastAPI Web Scraper with Redis and Celery..."

# Check if Redis is running
redis-cli ping > /dev/null 2>&1
if [ $? -ne 0 ]; then
    echo "Starting Redis server..."
    redis-server --daemonize yes
    sleep 2
fi

# Export environment variables
export PYTHONPATH="${PYTHONPATH}:$(pwd)"
export REDIS_URL="redis://localhost:6379/0"

# Start Celery worker in background
echo "Starting Celery worker..."
celery -A app.core.celery_app worker --loglevel=info --concurrency=2 --detach

# Optional: Start Flower for monitoring
echo "Starting Flower monitoring (optional)..."
celery -A app.core.celery_app flower --port=5555 --detach

# Start FastAPI application
echo "Starting FastAPI application..."
cd app && python main.py

# Cleanup function
cleanup() {
    echo "Shutting down services..."
    pkill -f "celery worker"
    pkill -f "celery flower"
    redis-cli shutdown
}

# Set trap to cleanup on exit
trap cleanup EXIT