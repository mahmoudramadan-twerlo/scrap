# app/models/scraping.py
from pydantic import BaseModel, Field, validator
from typing import List, Optional, Dict

# Pydantic Models
class LoginConfigModel(BaseModel):
    enabled: bool = False
    login_url: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    username_field: str = "username"
    password_field: str = "password"
    submit_button: str = "submit"
    login_check_url: Optional[str] = None
    success_indicators: List[str] = ["dashboard", "profile", "logout", "welcome"]
    failure_indicators: List[str] = ["error", "invalid", "incorrect", "failed"]
    two_factor_enabled: bool = False
    captcha_handling: bool = False
    session_duration: int = 3600
    save_session: bool = True

class ScrapingConfigModel(BaseModel):
    base_url: str = Field(..., description="Target website URL")
    max_pages: int = Field(100, ge=1, le=10000, description="Maximum pages to scrape")
    delay_min: float = Field(1.0, ge=0.1, le=30.0)
    delay_max: float = Field(3.0, ge=0.1, le=30.0)
    use_selenium: bool = True
    prioritize_language: Optional[str] = None
    respect_robots: bool = True
    max_workers: int = Field(3, ge=1, le=10)
    timeout: int = Field(30, ge=5, le=120)
    download_media: bool = False
    follow_redirects: bool = True
    include_patterns: List[str] = []
    exclude_patterns: List[str] = []
    depth_limit: int = Field(10, ge=1, le=50)
    login_config: Optional[LoginConfigModel] = None
    proxy: Optional[str] = None
    user_agent_rotation: bool = True
    handle_cookies: bool = True
    javascript_timeout: int = 15
    scroll_attempts: int = 10
    save_html: bool = True
    save_frequency: int = Field(5, ge=1, le=100)
    resume_on_restart: bool = True
    backup_interval: int = 50

    @validator('base_url')
    def validate_url(cls, v):
        if not v.startswith(('http://', 'https://')):
            raise ValueError('URL must start with http:// or https://')
        return v

class QuickConfigRequest(BaseModel):
    url: str
    website_type: str = "general"
    max_pages: int = 100
    use_login: bool = False

class AnalysisRequest(BaseModel):
    url: str

class BatchScrapingRequest(BaseModel):
    websites: List[ScrapingConfigModel]
    max_concurrent: int = Field(2, ge=1, le=5)

class TaskStatus(BaseModel):
    task_id: str
    status: str
    progress: Dict
    result: Optional[Dict] = None
    error: Optional[str] = None
    created_at: str
    updated_at: str
