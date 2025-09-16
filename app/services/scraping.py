# app/services/scraping.py
import logging
from typing import Dict, List, Optional
from app.core.scraper.database import ScrapingRepository

logger = logging.getLogger(__name__)

class ScrapingService:
    def __init__(self, db_repository: ScrapingRepository):
        self.db_repository = db_repository
    
    def get_scraping_stats(self) -> Dict:
        """Get scraping statistics"""
        return self.db_repository.get_scraping_stats()
    
    def get_url_info(self, url: str) -> Optional[Dict]:
        """Get information about a specific URL"""
        return self.db_repository.get_url_info(url)
    
    def is_url_processed(self, url: str) -> Optional[str]:
        """Check if a URL has been processed"""
        return self.db_repository.is_url_processed(url)
    
    def cleanup_old_data(self, days_old: int = 30) -> int:
        """Clean up old data from database"""
        return self.db_repository.cleanup_old_data(days_old)