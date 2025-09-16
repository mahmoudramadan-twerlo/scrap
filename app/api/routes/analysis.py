# app/api/routes/analysis.py
from fastapi import APIRouter, HTTPException, Query
import logging

# Import your existing modules
from app.core.analyzer.website_analyzer import WebsiteAnalyzer
from app.core.processor.content_processor import ContentProcessor
from app.quick_config import generate_quick_config
from app.models.scraping import QuickConfigRequest, AnalysisRequest


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create a router instead of app
router = APIRouter(
    prefix="/analysis",  # Optional: add a prefix for all routes
    tags=["analysis"],  # Optional: add tags for documentation
    responses={404: {"description": "Not found"}},
)

@router.post("/analyze")
async def analyze_website(request: AnalysisRequest):
    """Analyze a website structure and return recommendations"""
    try:
        analyzer = WebsiteAnalyzer(request.url)
        analysis = analyzer.analyze()
        
        if analysis:
            return {
                "status": "success",
                "analysis": analysis,
                "suggested_config": analysis.get('suggested_config', {})
            }
        else:
            raise HTTPException(status_code=400, detail="Failed to analyze website")
    
    except Exception as e:
        logger.error(f"Website analysis failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/quick-config")
async def generate_quick_configuration(request: QuickConfigRequest):
    """Generate a quick configuration for common website types"""
    try:
        config = generate_quick_config(
            request.url,
            request.website_type,
            request.max_pages,
            request.use_login
        )
        
        return {
            "status": "success",
            "config": config,
            "message": f"Configuration generated for {request.website_type} website"
        }
    
    except Exception as e:
        logger.error(f"Quick config generation failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/database/stats")
async def get_database_stats(db_path: str = Query("vector_db")):
    """Get vector database statistics"""
    try:
        processor = ContentProcessor()
        stats = processor.get_database_stats(db_path)
        
        return {
            "status": "success",
            "stats": stats
        }
        
    except Exception as e:
        logger.error(f"Stats retrieval failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
