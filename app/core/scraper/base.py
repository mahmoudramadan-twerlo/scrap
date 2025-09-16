# app/core/scraper/base.py
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass
from pathlib import Path
import logging
import time
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
import hashlib
import re

logger = logging.getLogger(__name__)

@dataclass
class ProcessingResult:
    """Result of content processing"""
    success: bool
    content: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None
    processing_time: float = 0.0
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'success': self.success,
            'content': self.content,
            'error': self.error,
            'metadata': self.metadata,
            'processing_time': self.processing_time
        }

@dataclass
class ProcessingConfig:
    """Configuration for content processing"""
    extract_text: bool = True
    extract_links: bool = True
    extract_images: bool = False
    extract_metadata: bool = True
    clean_html: bool = True
    detect_language: bool = True
    min_text_length: int = 100
    max_text_length: int = 1000000
    custom_selectors: Dict[str, str] = None
    exclude_tags: List[str] = None
    
    def __post_init__(self):
        if self.custom_selectors is None:
            self.custom_selectors = {}
        if self.exclude_tags is None:
            self.exclude_tags = ['script', 'style', 'nav', 'header', 'footer', 'aside']

class BaseProcessor(ABC):
    """Abstract base class for content processors"""
    
    def __init__(self, config: ProcessingConfig = None):
        self.config = config or ProcessingConfig()
        self.logger = logging.getLogger(self.__class__.__name__)
    
    @abstractmethod
    def process(self, input_data: Any, **kwargs) -> ProcessingResult:
        """Process input data and return result"""
        pass
    
    def _measure_time(self, func, *args, **kwargs):
        """Measure execution time of a function"""
        start_time = time.time()
        result = func(*args, **kwargs)
        end_time = time.time()
        return result, end_time - start_time
    
    def _validate_input(self, input_data: Any) -> bool:
        """Validate input data"""
        return input_data is not None
    
    def _create_error_result(self, error_message: str, metadata: Dict = None) -> ProcessingResult:
        """Create error result"""
        return ProcessingResult(
            success=False,
            error=error_message,
            metadata=metadata or {}
        )
    
    def _create_success_result(self, content: Dict, metadata: Dict = None, processing_time: float = 0.0) -> ProcessingResult:
        """Create success result"""
        return ProcessingResult(
            success=True,
            content=content,
            metadata=metadata or {},
            processing_time=processing_time
        )

class HTMLProcessor(BaseProcessor):
    """Base class for HTML content processing"""
    
    def __init__(self, config: ProcessingConfig = None):
        super().__init__(config)
    
    def process(self, html_content: str, url: str = None, **kwargs) -> ProcessingResult:
        """Process HTML content"""
        if not self._validate_input(html_content):
            return self._create_error_result("Invalid HTML content provided")
        
        try:
            result, processing_time = self._measure_time(self._process_html, html_content, url, **kwargs)
            result.processing_time = processing_time
            return result
        except Exception as e:
            self.logger.error(f"Error processing HTML: {e}")
            return self._create_error_result(f"Processing failed: {str(e)}")
    
    def _process_html(self, html_content: str, url: str = None, **kwargs) -> ProcessingResult:
        """Internal HTML processing method"""
        soup = BeautifulSoup(html_content, 'html.parser')
        
        # Remove unwanted elements
        for tag in self.config.exclude_tags:
            for element in soup.find_all(tag):
                element.decompose()
        
        content = {}
        metadata = {
            'url': url,
            'processing_timestamp': time.time(),
            'html_length': len(html_content)
        }
        
        # Extract text content
        if self.config.extract_text:
            content['text'] = self._extract_text(soup)
            content['word_count'] = len(content['text'].split())
            metadata['text_length'] = len(content['text'])
        
        # Extract links
        if self.config.extract_links:
            content['links'] = self._extract_links(soup, url)
            metadata['links_count'] = len(content['links'])
        
        # Extract images
        if self.config.extract_images:
            content['images'] = self._extract_images(soup, url)
            metadata['images_count'] = len(content['images'])
        
        # Extract metadata
        if self.config.extract_metadata:
            content['metadata'] = self._extract_page_metadata(soup)
        
        # Language detection
        if self.config.detect_language and content.get('text'):
            content['language'] = self._detect_language(content['text'])
        
        # Validate text length
        if content.get('text') and len(content['text']) < self.config.min_text_length:
            return self._create_error_result("Extracted text too short", metadata)
        
        return self._create_success_result(content, metadata)
    
    def _extract_text(self, soup: BeautifulSoup) -> str:
        """Extract clean text from HTML"""
        # Try custom selectors first
        for selector_name, selector in self.config.custom_selectors.items():
            if selector_name in ['main_content', 'content', 'article']:
                element = soup.select_one(selector)
                if element:
                    return self._clean_text(element.get_text())
        
        # Try common content selectors
        content_selectors = [
            'main', '[role="main"]', '.main-content', '.content',
            'article', '.article', '.post-content', '.entry-content'
        ]
        
        for selector in content_selectors:
            element = soup.select_one(selector)
            if element:
                return self._clean_text(element.get_text())
        
        # Fallback to body
        body = soup.find('body')
        if body:
            return self._clean_text(body.get_text())
        
        return self._clean_text(soup.get_text())
    
    def _extract_links(self, soup: BeautifulSoup, base_url: str = None) -> List[Dict[str, str]]:
        """Extract links from HTML"""
        links = []
        for link in soup.find_all('a', href=True):
            href = link['href'].strip()
            text = self._clean_text(link.get_text())
            
            # Convert relative URLs to absolute
            if base_url and href:
                href = urljoin(base_url, href)
            
            if href and href.startswith(('http://', 'https://')):
                links.append({
                    'url': href,
                    'text': text,
                    'title': link.get('title', ''),
                    'rel': link.get('rel', [])
                })
        
        return links
    
    def _extract_images(self, soup: BeautifulSoup, base_url: str = None) -> List[Dict[str, str]]:
        """Extract images from HTML"""
        images = []
        for img in soup.find_all('img'):
            src = img.get('src', '').strip()
            if not src:
                continue
            
            # Convert relative URLs to absolute
            if base_url:
                src = urljoin(base_url, src)
            
            if src.startswith(('http://', 'https://')):
                images.append({
                    'url': src,
                    'alt': img.get('alt', ''),
                    'title': img.get('title', ''),
                    'width': img.get('width', ''),
                    'height': img.get('height', '')
                })
        
        return images
    
    def _extract_page_metadata(self, soup: BeautifulSoup) -> Dict[str, str]:
        """Extract page metadata"""
        metadata = {}
        
        # Title
        title = soup.find('title')
        if title:
            metadata['title'] = title.get_text().strip()
        
        # Meta tags
        for meta in soup.find_all('meta'):
            name = meta.get('name', '').lower()
            content = meta.get('content', '').strip()
            
            if name and content:
                metadata[f'meta_{name}'] = content
            
            # Open Graph tags
            property_attr = meta.get('property', '').lower()
            if property_attr.startswith('og:'):
                metadata[property_attr.replace(':', '_')] = content
        
        # Headings
        headings = []
        for level in range(1, 7):
            for heading in soup.find_all(f'h{level}'):
                headings.append({
                    'level': level,
                    'text': self._clean_text(heading.get_text())
                })
        metadata['headings'] = headings
        
        return metadata
    
    def _clean_text(self, text: str) -> str:
        """Clean and normalize text"""
        if not text:
            return ""
        
        # Remove extra whitespace
        text = re.sub(r'\s+', ' ', text)
        text = text.strip()
        
        # Remove control characters
        text = re.sub(r'[\x00-\x08\x0B-\x0C\x0E-\x1F\x7F]', '', text)
        
        return text
    
    def _detect_language(self, text: str) -> str:
        """Detect language of text"""
        try:
            from langdetect import detect
            if len(text) > 50:
                return detect(text)
        except ImportError:
            self.logger.warning("langdetect not available for language detection")
        except Exception as e:
            self.logger.debug(f"Language detection failed: {e}")
        
        return 'en'  # Default to English
    
    def get_content_hash(self, content: str) -> str:
        """Generate hash for content deduplication"""
        return hashlib.md5(content.encode('utf-8')).hexdigest()

class ContentValidator:
    """Validator for processed content"""
    
    @staticmethod
    def validate_processing_result(result: ProcessingResult) -> bool:
        """Validate processing result"""
        if not result.success:
            return False
        
        if not result.content:
            return False
        
        # Check for minimum content requirements
        if 'text' in result.content:
            text = result.content['text']
            if not text or len(text.strip()) < 50:
                return False
        
        return True
    
    @staticmethod
    def validate_extracted_content(content: Dict[str, Any]) -> List[str]:
        """Validate extracted content and return list of issues"""
        issues = []
        
        if not content:
            issues.append("No content extracted")
            return issues
        
        # Check text content
        if 'text' in content:
            text = content['text']
            if not text or not text.strip():
                issues.append("Empty text content")
            elif len(text.strip()) < 100:
                issues.append("Text content too short")
        
        # Check links
        if 'links' in content:
            links = content['links']
            if not isinstance(links, list):
                issues.append("Invalid links format")
            elif len(links) == 0:
                issues.append("No links extracted")
        
        # Check metadata
        if 'metadata' in content:
            metadata = content['metadata']
            if not isinstance(metadata, dict):
                issues.append("Invalid metadata format")
            elif not metadata.get('title'):
                issues.append("No page title found")
        
        return issues

class ProcessorFactory:
    """Factory for creating processors"""
    
    _processors = {
        'html': HTMLProcessor,
    }
    
    @classmethod
    def create_processor(cls, processor_type: str, config: ProcessingConfig = None) -> BaseProcessor:
        """Create processor instance"""
        if processor_type not in cls._processors:
            raise ValueError(f"Unknown processor type: {processor_type}")
        
        processor_class = cls._processors[processor_type]
        return processor_class(config)
    
    @classmethod
    def register_processor(cls, processor_type: str, processor_class):
        """Register new processor type"""
        if not issubclass(processor_class, BaseProcessor):
            raise ValueError("Processor class must inherit from BaseProcessor")
        
        cls._processors[processor_type] = processor_class
    
    @classmethod
    def list_processors(cls) -> List[str]:
        """List available processor types"""
        return list(cls._processors.keys())