# app/core/scraper/__init__.py
from app.core.scraper.base import BaseProcessor, HTMLProcessor, ContentValidator, ProcessorFactory
from app.core.scraper.database import DatabaseManager, ScrapingRepository, SessionManager, PerformanceTracker, create_database_manager
from app.core.scraper.requests_scraper import RequestsScraper, RequestsConfig, create_fast_scraper, create_robust_scraper, create_stealth_scraper
from app.core.scraper.selenium_scraper import SeleniumScraper, SeleniumConfig, create_fast_selenium_scraper, create_comprehensive_selenium_scraper, create_stealth_selenium_scraper

# Import the main scraper class
try:
    from app.core.scraper.scraper import BugFixedScraper, ScrapingConfig, LoginConfig
except ImportError:
    # Fallback if the main scraper file isn't available
    class BugFixedScraper:
        pass
    
    class ScrapingConfig:
        pass
    
    class LoginConfig:
        pass

__all__ = [
    "BaseProcessor",
    "HTMLProcessor",
    "ContentValidator",
    "ProcessorFactory",
    "DatabaseManager",
    "ScrapingRepository", 
    "SessionManager",
    "PerformanceTracker",
    "create_database_manager",
    "RequestsScraper",
    "RequestsConfig",
    "create_fast_scraper",
    "create_robust_scraper",
    "create_stealth_scraper",
    "SeleniumScraper",
    "SeleniumConfig",
    "create_fast_selenium_scraper",
    "create_comprehensive_selenium_scraper",
    "create_stealth_selenium_scraper",
    "BugFixedScraper",
    "ScrapingConfig",
    "LoginConfig"
]