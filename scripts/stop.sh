# stop.sh - Stop script
#!/bin/bash

echo "Stopping FastAPI Web Scraper..."

# Stop Docker containers if running
if docker ps | grep -q web-scraper-api; then
    echo "Stopping Docker containers..."
    docker-compose down 2>/dev/null || docker stop web-scraper-api
fi

# Kill any uvicorn processes
if pgrep -f "uvicorn main:app" > /dev/null; then
    echo "Stopping uvicorn processes..."
    pkill -f "uvicorn main:app"
fi

echo "All services stopped."
