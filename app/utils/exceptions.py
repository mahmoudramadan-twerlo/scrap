# app/utils/exceptions.py
from fastapi import HTTPException
from typing import Any, Dict, Optional

class ScrapingException(HTTPException):
    def __init__(
        self,
        status_code: int = 500,
        detail: Any = None,
        headers: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(status_code, detail, headers)

class ValidationException(ScrapingException):
    def __init__(self, detail: str):
        super().__init__(status_code=422, detail=detail)

class ScrapingError(Exception):
    """Base exception for scraping errors"""
    pass

class ProcessingError(Exception):
    """Base exception for processing errors"""
    pass

class ValidationError(Exception):
    """Base exception for validation errors"""
    pass