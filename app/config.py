from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    # App Configuration
    app_name: str = "FastAPI Web Scraper"
    debug: bool = False
    api_host: str = "0.0.0.0"  # Added this field
    api_port: int = 8000       # Added this field
    host: str = "0.0.0.0"      # Keep both host and api_host for compatibility
    port: int = 8000           # Keep both port and api_port for compatibility
    workers: int = 1           # Added this field
    
    # Database settings
    database_url: Optional[str] = None

    # Redis Configuration
    redis_url: str = "redis://redis:6379/0"
    redis_password: Optional[str] = None
    redis_db: int = 0          # Added this field
    
    # Celery Configuration
    celery_broker_url: str = "redis://redis:6379/0"      # Added this field
    celery_result_backend: str = "redis://redis:6379/0"  # Added this field
    celery_task_serializer: str = "json"                     # Added this field
    celery_result_serializer: str = "json"                   # Added this field
    celery_accept_content: str = "json"                      # Added this field
    celery_timezone: str = "UTC"                             # Added this field
    celery_enable_utc: bool = True                           # Added this field
    
    # Task Configuration
    max_celery_workers: int = 4                              # Added this field
    celery_task_time_limit: int = 1800                       # Added this field
    celery_task_soft_time_limit: int = 1500                  # Added this field
    
    # Chrome settings
    chrome_bin: str = "/usr/bin/chromium"
    chromedriver_path: str = "/usr/bin/chromedriver"
    headless: bool = True      # Added this field
    
    # Storage paths
    scraped_content_dir: str = "./data/scraped_content"
    markdown_output_dir: str = "./data/markdown_output"
    vector_db_dir: str = "./data/vector_db"
    uploads_dir: str = "./data/uploads"
    logs_dir: str = "./logs"   # Added this field
    
    # Default Scraping Settings
    default_max_pages: int = 100                             # Added this field
    default_delay_min: float = 1.0                           # Added this field
    default_delay_max: float = 3.0                           # Added this field
    default_max_workers: int = 3                             # Added this field
    
    # Vector Database Settings
    default_embedding_model: str = "all-MiniLM-L6-v2"       # Added this field
    default_chunk_size: int = 1000                           # Added this field
    default_batch_size: int = 32                             # Added this field
    
    # Security
    secret_key: str = "your-secret-key"
    allowed_hosts: list = ["localhost", "127.0.0.1"]
    
    class Config:
        env_file = ".env"
        # Allow extra fields if you want to be more flexible
        # extra = "allow"  # Uncomment this line if you want to allow extra env vars

settings = Settings()