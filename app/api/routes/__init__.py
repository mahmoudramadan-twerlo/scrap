# app/api/routes/__init__.py
from fastapi import APIRouter
from app.api.routes.analysis import router as analysis_router
from app.api.routes.content import router as content_router
from app.api.routes.files import router as files_router
from app.api.routes.scraping import router as scraping_router
from app.api.routes.health import router as health_router
# from app.api.routes.websockets import router as websocket_router

router = APIRouter()

# Include all route modules
router.include_router(analysis_router)
router.include_router(content_router)
router.include_router(files_router)
router.include_router(scraping_router)
router.include_router(health_router)
# router.include_router(websocket_router)

__all__ = [
    "analysis_router",
    "content_router", 
    "files_router",
    "scraping_router",
    "health_router",
    "websocket_router",
    "router"  # the main combined router
]