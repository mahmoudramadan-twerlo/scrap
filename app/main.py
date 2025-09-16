# app/main.py 
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
import logging
from pathlib import Path
from contextlib import asynccontextmanager
from app.api.routes import router as api_router
from app.config import settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events"""
    # Startup
    logger.info("Starting FastAPI Web Scraper")
    
    # Create necessary directories
    Path("scraped_content").mkdir(exist_ok=True)
    Path("markdown_output").mkdir(exist_ok=True)
    Path("vector_db").mkdir(exist_ok=True)
    Path("uploads").mkdir(exist_ok=True)
    Path("static").mkdir(exist_ok=True)  # Create static directory
    
    yield
    
    # Shutdown
    logger.info("Shutting down FastAPI Web Scraper")

app = FastAPI(
    title="Web Scraper API",
    description="A comprehensive web scraping API with content processing capabilities",
    version="1.0.0",
    lifespan=lifespan
)

# Configure templates
templates = Jinja2Templates(directory="app/templates") 

# Mount static files directory
app.mount("/static", StaticFiles(directory="app/static"), name="static")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    # allow_origins=["http://localhost:3000", "http://localhost:8000"],  # Specify allowed origins
    allow_origins=["*"],
    allow_credentials=True,
    # allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include the auth router
app.include_router(api_router, prefix="/api")

@app.get("/", response_class=HTMLResponse)
async def root():
    """API documentation homepage"""
    return """
    <html>
        <head>
            <title>Web Scraper API</title>
            <style>
                body { font-family: Arial, sans-serif; margin: 40px; }
                .endpoint { margin: 20px 0; padding: 15px; border-left: 4px solid #007acc; background: #f5f5f5; }
                .method { font-weight: bold; color: #007acc; }
            </style>
        </head>
        <body>
            <h1>Web Scraper API</h1>
            <p>A comprehensive web scraping API with content processing capabilities.</p>
            
            <h2>Quick Start</h2>
            <div class="endpoint">
                <div class="method">POST /scrape</div>
                <p>Start a new scraping task</p>
            </div>
            
            <div class="endpoint">
                <div class="method">GET /tasks/{task_id}</div>
                <p>Check task status and results</p>
            </div>
            
            <div class="endpoint">
                <div class="method">POST /analyze</div>
                <p>Analyze a website structure</p>
            </div>
            
            <div class="endpoint">
                <div class="method">POST /quick-config</div>
                <p>Generate quick configuration</p>
            </div>
            
            <div class="endpoint">
                <div class="method">POST /process-content</div>
                <p>Process scraped content</p>
            </div>
            
            <div class="endpoint">
                <div class="method">POST /search</div>
                <p>Search vector database</p>
            </div>
            
            <p><a href="/docs">View full API documentation</a></p>
        </body>
    </html>
    """

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    """Alternative dashboard endpoint"""
    return templates.TemplateResponse("dashboard.html", {"request": request})

# Run the application
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=settings.host, port=settings.port)
    # uvicorn.run(app, host="0.0.0.0", port=8000)
