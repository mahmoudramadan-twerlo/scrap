# app/api/dependencies.py
from fastapi import Depends
from app.core.scraper.database import ScrapingDatabase
from app.services.scraping import ScrapingService

def get_database() -> ScrapingDatabase:
    return ScrapingDatabase("scraping.db")

def get_scraping_service(
    db: ScrapingDatabase = Depends(get_database)
) -> ScrapingService:
    return ScrapingService(db)
