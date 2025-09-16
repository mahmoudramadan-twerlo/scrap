# app/api/routes/files.py
from fastapi import APIRouter, HTTPException, Query, File, UploadFile
from fastapi.responses import FileResponse, HTMLResponse
import shutil
import yaml
import logging
from pathlib import Path
import os

# Import your existing modules
from app.models.scraping import ScrapingConfigModel

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create a router instead of app
router = APIRouter(
    prefix="/files",  # Optional: add a prefix for all routes
    tags=["files"],  # Optional: add tags for documentation
    responses={404: {"description": "Not found"}},
)

@router.get("/list")
async def list_scraped_files():
    """List all scraped content directories"""
    scraped_dir = Path("scraped_content")
    if not scraped_dir.exists():
        return {"directories": []}
    
    directories = []
    for item in scraped_dir.iterdir():
        if item.is_dir():
            json_count = len(list((item / "json").glob("*.json"))) if (item / "json").exists() else 0
            html_count = len(list((item / "html").glob("*.html"))) if (item / "html").exists() else 0
            
            directories.append({
                "name": item.name,
                "path": str(item),
                "json_files": json_count,
                "html_files": html_count,
                "has_report": (item / "report.html").exists(),
                "has_database": (item / "scraping.db").exists()
            })
    
    return {"directories": directories}

@router.get("/download/{directory}")
async def download_scraped_content(directory: str, file_type: str = Query("json")):
    """Download scraped content as ZIP file"""
    # Validate directory name to prevent path traversal
    if not directory.replace('_', '').replace('-', '').isalnum():
        raise HTTPException(status_code=400, detail="Invalid directory name")
    
    scraped_dir = Path("scraped_content") / directory
    
    try:
        scraped_dir = scraped_dir.resolve()
        base_dir = Path("scraped_content").resolve()
        scraped_dir.relative_to(base_dir)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid directory path")
    
    if not scraped_dir.exists():
        raise HTTPException(status_code=404, detail="Directory not found")
    
    # Validate file_type parameter
    valid_types = ["json", "html", "all"]
    if file_type not in valid_types:
        raise HTTPException(status_code=400, detail=f"Invalid file type. Must be one of: {valid_types}")
    
    
    if file_type == "json":
        source_dir = scraped_dir / "json"
    elif file_type == "html":
        source_dir = scraped_dir / "html"
    elif file_type == "all":
        source_dir = scraped_dir
    else:
        raise HTTPException(status_code=400, detail="Invalid file type")
    
    if not source_dir.exists():
        raise HTTPException(status_code=404, detail=f"{file_type} directory not found")
    
    # Create ZIP file
    zip_path = f"temp_{directory}_{file_type}.zip"
    shutil.make_archive(zip_path[:-4], 'zip', source_dir)
    
    return FileResponse(
        zip_path, 
        filename=f"{directory}_{file_type}.zip",
        media_type="application/zip"
    )

@router.get("/report/{directory}", response_class=HTMLResponse)
async def get_scraping_report(directory: str):
    """Get HTML report for a scraping job"""
    report_path = Path("scraped_content") / directory / "report.html"
    
    if not report_path.exists():
        raise HTTPException(status_code=404, detail="Report not found")
    
    with open(report_path, 'r', encoding='utf-8') as f:
        return f.read()

@router.post("/upload/config")
async def upload_config_file(file: UploadFile = File(...)):
    """Upload a configuration YAML file"""
    if not file.filename.endswith(('.yaml', '.yml')):
        raise HTTPException(status_code=400, detail="File must be a YAML file")
    
    try:
        content = await file.read()
        config_data = yaml.safe_load(content.decode())
        
        # Validate configuration
        config_model = ScrapingConfigModel(**config_data)
        
        # Save uploaded config
        upload_path = Path("uploads") / file.filename
        with open(upload_path, 'wb') as f:
            f.write(content)
        
        return {
            "status": "success",
            "filename": file.filename,
            "config": config_model.dict(),
            "message": "Configuration uploaded and validated"
        }
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid configuration: {str(e)}")
