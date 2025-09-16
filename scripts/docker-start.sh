# docker-start.sh - Docker startup script
#!/bin/bash

echo "FastAPI Web Scraper - Docker Setup"
echo "=================================="

# Build and start with Docker Compose
if [ -f "docker-compose.yml" ]; then
    echo "Starting with Docker Compose..."
    docker-compose up --build -d
    
    echo "Services started!"
    echo "Dashboard: http://localhost:8000"
    echo "API Docs: http://localhost:8000/docs"
    
    # Show logs
    echo "Showing logs (Ctrl+C to exit):"
    docker-compose logs -f web-scraper-api
    
else
    echo "docker-compose.yml not found. Building single container..."
    
    # Build image
    docker build -t web-scraper-api .
    
    # Run container
    docker run -d \
        --name web-scraper-api \
        -p 8000:8000 \
        -v $(pwd)/scraped_content:/app/scraped_content \
        -v $(pwd)/markdown_output:/app/markdown_output \
        -v $(pwd)/vector_db:/app/vector_db \
        -v $(pwd)/uploads:/app/uploads \
        web-scraper-api
    
    echo "Container started!"
    echo "Dashboard: http://localhost:8000"
    echo "API Docs: http://localhost:8000/docs"
    
    # Show logs
    echo "Showing logs (Ctrl+C to exit):"
    docker logs -f web-scraper-api
fi
