# app/core/scraper/requests_scraper.py
import requests
import time
import logging
from typing import Dict, List, Optional, Any, Union
from urllib.parse import urljoin, urlparse, quote
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import random
from dataclasses import dataclass
from fake_useragent import UserAgent
import json
from pathlib import Path
import gzip
import tempfile
import hashlib
from requests.cookies import RequestsCookieJar
from http.cookiejar import MozillaCookieJar
import tldextract
import ssl
import socket
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

@dataclass
class RequestsConfig:
    """Configuration for requests-based scraping"""
    timeout: int = 30
    max_retries: int = 3
    backoff_factor: float = 0.3
    status_forcelist: List[int] = None
    user_agent_rotation: bool = True
    proxy: Optional[str] = None
    proxy_rotation: List[str] = None
    verify_ssl: bool = True
    allow_redirects: bool = True
    max_redirects: int = 10
    compression: bool = True
    keep_alive: bool = True
    pool_connections: int = 10
    pool_maxsize: int = 20
    cookies_file: Optional[str] = None
    custom_headers: Dict[str, str] = None
    rate_limit: float = 1.0  # seconds between requests
    respect_robots_txt: bool = True
    
    def __post_init__(self):
        if self.status_forcelist is None:
            self.status_forcelist = [429, 500, 502, 503, 504]
        if self.custom_headers is None:
            self.custom_headers = {}
        if self.proxy_rotation is None:
            self.proxy_rotation = []

class RequestsScraper:
    """HTTP requests-based scraper with advanced features"""
    
    def __init__(self, config: RequestsConfig = None):
        self.config = config or RequestsConfig()
        self.session = self._create_session()
        self.user_agent = self._setup_user_agent()
        self.last_request_time = 0
        self.proxy_index = 0
        self.request_count = 0
        self.robots_cache = {}
        
        logger.info("RequestsScraper initialized")
    
    def _create_session(self) -> requests.Session:
        """Create configured requests session"""
        session = requests.Session()
        
        # Setup retry strategy
        retry_strategy = Retry(
            total=self.config.max_retries,
            status_forcelist=self.config.status_forcelist,
            backoff_factor=self.config.backoff_factor,
            raise_on_redirect=False,
            raise_on_status=False
        )
        
        # Setup adapters
        adapter = HTTPAdapter(
            max_retries=retry_strategy,
            pool_connections=self.config.pool_connections,
            pool_maxsize=self.config.pool_maxsize
        )
        
        session.mount("http://", adapter)
        session.mount("https://", adapter)
        
        # Configure session
        session.verify = self.config.verify_ssl
        session.allow_redirects = self.config.allow_redirects
        session.max_redirects = self.config.max_redirects
        
        # Setup compression
        if self.config.compression:
            session.headers.update({
                'Accept-Encoding': 'gzip, deflate, br'
            })
        
        # Load cookies if specified
        if self.config.cookies_file and Path(self.config.cookies_file).exists():
            self._load_cookies(session)
        
        return session
    
    def _setup_user_agent(self):
        """Setup user agent rotation"""
        if self.config.user_agent_rotation:
            try:
                return UserAgent()
            except Exception as e:
                logger.warning(f"Failed to initialize UserAgent: {e}")
                return None
        return None
    
    def _load_cookies(self, session: requests.Session):
        """Load cookies from file"""
        try:
            cookie_jar = MozillaCookieJar(self.config.cookies_file)
            cookie_jar.load(ignore_discard=True, ignore_expires=True)
            session.cookies = cookie_jar
            logger.info(f"Loaded cookies from {self.config.cookies_file}")
        except Exception as e:
            logger.warning(f"Failed to load cookies: {e}")
    
    def _get_headers(self, url: str = None) -> Dict[str, str]:
        """Generate headers for request"""
        headers = {
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Cache-Control': 'max-age=0'
        }
        
        # Add user agent
        if self.user_agent:
            try:
                headers['User-Agent'] = self.user_agent.random
            except:
                headers['User-Agent'] = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        else:
            headers['User-Agent'] = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        
        # Add referer for subsequent requests
        if url and self.request_count > 0:
            try:
                parsed = urlparse(url)
                headers['Referer'] = f"{parsed.scheme}://{parsed.netloc}/"
            except:
                pass
        
        # Add custom headers
        headers.update(self.config.custom_headers)
        
        return headers
    
    def _get_proxy(self) -> Optional[Dict[str, str]]:
        """Get proxy for request"""
        if self.config.proxy:
            return {
                'http': self.config.proxy,
                'https': self.config.proxy
            }
        
        if self.config.proxy_rotation:
            proxy = self.config.proxy_rotation[self.proxy_index % len(self.config.proxy_rotation)]
            self.proxy_index += 1
            return {
                'http': proxy,
                'https': proxy
            }
        
        return None
    
    def _rate_limit(self):
        """Apply rate limiting"""
        if self.config.rate_limit > 0:
            elapsed = time.time() - self.last_request_time
            if elapsed < self.config.rate_limit:
                sleep_time = self.config.rate_limit - elapsed
                time.sleep(sleep_time)
        
        self.last_request_time = time.time()
    
    def _check_robots_txt(self, url: str) -> bool:
        """Check if URL is allowed by robots.txt"""
        if not self.config.respect_robots_txt:
            return True
        
        try:
            parsed = urlparse(url)
            base_url = f"{parsed.scheme}://{parsed.netloc}"
            
            if base_url not in self.robots_cache:
                from urllib.robotparser import RobotFileParser
                
                robots_url = urljoin(base_url, '/robots.txt')
                rp = RobotFileParser()
                rp.set_url(robots_url)
                
                try:
                    rp.read()
                    self.robots_cache[base_url] = rp
                except:
                    # If robots.txt can't be fetched, assume allowed
                    self.robots_cache[base_url] = None
                    return True
            
            robots_parser = self.robots_cache[base_url]
            if robots_parser:
                user_agent = '*'  # Check for generic user agent
                return robots_parser.can_fetch(user_agent, url)
            
            return True
            
        except Exception as e:
            logger.debug(f"Error checking robots.txt: {e}")
            return True
    
    def scrape_url(self, url: str, **kwargs) -> Dict[str, Any]:
        """Scrape a single URL with comprehensive error handling"""
        start_time = time.time()
        
        # Validate URL
        if not self._validate_url(url):
            return self._create_error_response(url, "Invalid URL format", start_time)
        
        # Check robots.txt
        if not self._check_robots_txt(url):
            return self._create_error_response(url, "Blocked by robots.txt", start_time)
        
        # Apply rate limiting
        self._rate_limit()
        
        # Prepare request
        headers = self._get_headers(url)
        proxies = self._get_proxy()
        
        # Override config with kwargs
        timeout = kwargs.get('timeout', self.config.timeout)
        allow_redirects = kwargs.get('allow_redirects', self.config.allow_redirects)
        
        max_attempts = self.config.max_retries + 1
        last_exception = None
        
        for attempt in range(max_attempts):
            try:
                logger.debug(f"Attempting to scrape {url} (attempt {attempt + 1}/{max_attempts})")
                
                response = self.session.get(
                    url,
                    headers=headers,
                    proxies=proxies,
                    timeout=timeout,
                    allow_redirects=allow_redirects,
                    stream=kwargs.get('stream', False)
                )
                
                # Update request count
                self.request_count += 1
                
                # Process response
                return self._process_response(response, url, start_time)
                
            except requests.exceptions.RequestException as e:
                last_exception = e
                logger.warning(f"Request failed for {url} (attempt {attempt + 1}): {e}")
                
                # Wait before retry
                if attempt < max_attempts - 1:
                    wait_time = self.config.backoff_factor * (2 ** attempt)
                    time.sleep(wait_time)
                
                # Rotate proxy on failure
                if self.config.proxy_rotation and proxies:
                    proxies = self._get_proxy()
                
            except Exception as e:
                last_exception = e
                logger.error(f"Unexpected error scraping {url}: {e}")
                break
        
        # All attempts failed
        error_msg = str(last_exception) if last_exception else "Unknown error"
        return self._create_error_response(url, f"Failed after {max_attempts} attempts: {error_msg}", start_time)
    
    def _validate_url(self, url: str) -> bool:
        """Validate URL format"""
        try:
            parsed = urlparse(url)
            return bool(parsed.scheme and parsed.netloc)
        except:
            return False
    
    def _process_response(self, response: requests.Response, original_url: str, start_time: float) -> Dict[str, Any]:
        """Process HTTP response"""
        processing_time = time.time() - start_time
        
        # Basic response info
        result = {
            'url': original_url,
            'final_url': response.url,
            'status_code': response.status_code,
            'headers': dict(response.headers),
            'processing_time': processing_time,
            'timestamp': datetime.now().isoformat(),
            'success': response.ok
        }
        
        # Check for redirects
        if response.history:
            result['redirects'] = [r.url for r in response.history]
            result['redirect_count'] = len(response.history)
        
        # Handle different status codes
        if not response.ok:
            result['error'] = f"HTTP {response.status_code}: {response.reason}"
            result['content'] = None
            return result
        
        # Get content
        try:
            # Check content type
            content_type = response.headers.get('content-type', '').lower()
            result['content_type'] = content_type
            result['content_length'] = len(response.content)
            
            # Handle different content types
            if 'text/html' in content_type or 'application/xhtml+xml' in content_type:
                # HTML content
                encoding = response.encoding or 'utf-8'
                result['content'] = response.content.decode(encoding, errors='ignore')
                result['encoding'] = encoding
                
            elif 'application/json' in content_type:
                # JSON content
                result['content'] = response.json()
                result['content_format'] = 'json'
                
            elif 'text/' in content_type:
                # Other text content
                encoding = response.encoding or 'utf-8'
                result['content'] = response.content.decode(encoding, errors='ignore')
                result['encoding'] = encoding
                
            else:
                # Binary content
                result['content'] = response.content
                result['content_format'] = 'binary'
                result['is_binary'] = True
        
        except Exception as e:
            logger.error(f"Error processing response content for {original_url}: {e}")
            result['error'] = f"Content processing error: {str(e)}"
            result['content'] = None
        
        return result
    
    def _create_error_response(self, url: str, error_message: str, start_time: float) -> Dict[str, Any]:
        """Create error response"""
        return {
            'url': url,
            'final_url': url,
            'status_code': None,
            'success': False,
            'error': error_message,
            'content': None,
            'processing_time': time.time() - start_time,
            'timestamp': datetime.now().isoformat()
        }
    
    def scrape_multiple_urls(self, urls: List[str], max_workers: int = 3) -> List[Dict[str, Any]]:
        """Scrape multiple URLs with optional concurrency"""
        if max_workers <= 1:
            # Sequential processing
            results = []
            for url in urls:
                result = self.scrape_url(url)
                results.append(result)
            return results
        
        # Concurrent processing
        from concurrent.futures import ThreadPoolExecutor, as_completed
        
        results = []
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all tasks
            future_to_url = {
                executor.submit(self.scrape_url, url): url 
                for url in urls
            }
            
            # Collect results as they complete
            for future in as_completed(future_to_url):
                try:
                    result = future.result()
                    results.append(result)
                except Exception as e:
                    url = future_to_url[future]
                    logger.error(f"Error in thread processing {url}: {e}")
                    results.append(self._create_error_response(url, str(e), 0))
        
        # Sort results to match original order
        url_to_result = {r['url']: r for r in results}
        ordered_results = [url_to_result.get(url, self._create_error_response(url, "Missing result", 0)) for url in urls]
        
        return ordered_results
    
    def test_connection(self, url: str = "https://httpbin.org/get") -> Dict[str, Any]:
        """Test scraper connection and configuration"""
        logger.info("Testing scraper connection...")
        
        test_result = {
            'test_url': url,
            'timestamp': datetime.now().isoformat(),
            'configuration': {
                'timeout': self.config.timeout,
                'max_retries': self.config.max_retries,
                'user_agent_rotation': self.config.user_agent_rotation,
                'proxy': self.config.proxy,
                'verify_ssl': self.config.verify_ssl
            }
        }
        
        try:
            result = self.scrape_url(url)
            test_result.update({
                'connection_success': result['success'],
                'response_time': result['processing_time'],
                'status_code': result['status_code'],
                'final_url': result['final_url']
            })
            
            if result['success']:
                logger.info("Connection test successful")
            else:
                logger.warning(f"Connection test failed: {result.get('error')}")
            
        except Exception as e:
            test_result.update({
                'connection_success': False,
                'error': str(e)
            })
            logger.error(f"Connection test failed with exception: {e}")
        
        return test_result
    
    def save_cookies(self, filepath: str = None):
        """Save current cookies to file"""
        if not filepath:
            filepath = self.config.cookies_file or "cookies.txt"
        
        try:
            if hasattr(self.session.cookies, 'save'):
                self.session.cookies.save(filepath, ignore_discard=True, ignore_expires=True)
                logger.info(f"Cookies saved to {filepath}")
            else:
                # Fallback: save as JSON
                cookies_dict = {
                    cookie.name: cookie.value 
                    for cookie in self.session.cookies
                }
                with open(filepath, 'w') as f:
                    json.dump(cookies_dict, f)
                logger.info(f"Cookies saved as JSON to {filepath}")
                
        except Exception as e:
            logger.error(f"Failed to save cookies: {e}")
    
    def get_session_info(self) -> Dict[str, Any]:
        """Get current session information"""
        return {
            'request_count': self.request_count,
            'proxy_index': self.proxy_index,
            'last_request_time': self.last_request_time,
            'cookies_count': len(self.session.cookies),
            'headers': dict(self.session.headers),
            'proxies_available': len(self.config.proxy_rotation) if self.config.proxy_rotation else 0,
            'robots_cache_size': len(self.robots_cache)
        }
    
    def close(self):
        """Close session and cleanup resources"""
        try:
            if self.session:
                self.session.close()
                logger.info("Requests session closed")
        except Exception as e:
            logger.error(f"Error closing session: {e}")
    
    def __enter__(self):
        """Context manager entry"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        self.close()

class AdvancedRequestsScraper(RequestsScraper):
    """Advanced version with additional features"""
    
    def __init__(self, config: RequestsConfig = None):
        super().__init__(config)
        self.response_cache = {}
        self.failed_urls = set()
        self.performance_metrics = {}
    
    def scrape_url_with_caching(self, url: str, cache_duration: int = 3600, **kwargs) -> Dict[str, Any]:
        """Scrape URL with response caching"""
        cache_key = hashlib.md5(f"{url}_{json.dumps(sorted(kwargs.items()))}".encode()).hexdigest()
        
        # Check cache
        if cache_key in self.response_cache:
            cached_response, cache_time = self.response_cache[cache_key]
            if time.time() - cache_time < cache_duration:
                logger.debug(f"Using cached response for {url}")
                cached_response['from_cache'] = True
                return cached_response
        
        # Scrape fresh
        result = self.scrape_url(url, **kwargs)
        
        # Cache successful responses
        if result['success']:
            self.response_cache[cache_key] = (result.copy(), time.time())
            # Limit cache size
            if len(self.response_cache) > 1000:
                # Remove oldest entries
                oldest_keys = sorted(
                    self.response_cache.keys(), 
                    key=lambda k: self.response_cache[k][1]
                )[:100]
                for key in oldest_keys:
                    del self.response_cache[key]
        
        return result
    
    def scrape_with_form_handling(self, url: str, form_data: Dict = None, 
                                 form_selector: str = None) -> Dict[str, Any]:
        """Scrape URL with form submission capability"""
        # First get the page
        result = self.scrape_url(url)
        
        if not result['success'] or not form_data:
            return result
        
        try:
            from bs4 import BeautifulSoup
            
            soup = BeautifulSoup(result['content'], 'html.parser')
            
            # Find form
            if form_selector:
                form = soup.select_one(form_selector)
            else:
                form = soup.find('form')
            
            if not form:
                result['error'] = "No form found on page"
                return result
            
            # Get form action and method
            action = form.get('action', '')
            method = form.get('method', 'GET').upper()
            
            # Build form URL
            form_url = urljoin(url, action) if action else url
            
            # Collect existing form data
            form_fields = {}
            for input_elem in form.find_all(['input', 'select', 'textarea']):
                name = input_elem.get('name')
                if not name:
                    continue
                
                if input_elem.name == 'input':
                    input_type = input_elem.get('type', 'text')
                    if input_type in ['text', 'email', 'password', 'hidden']:
                        form_fields[name] = input_elem.get('value', '')
                elif input_elem.name == 'textarea':
                    form_fields[name] = input_elem.get_text()
                elif input_elem.name == 'select':
                    selected = input_elem.find('option', selected=True)
                    form_fields[name] = selected.get('value', '') if selected else ''
            
            # Override with provided data
            form_fields.update(form_data)
            
            # Submit form
            headers = self._get_headers(form_url)
            headers['Referer'] = url
            
            if method == 'POST':
                response = self.session.post(
                    form_url,
                    data=form_fields,
                    headers=headers,
                    timeout=self.config.timeout
                )
            else:
                response = self.session.get(
                    form_url,
                    params=form_fields,
                    headers=headers,
                    timeout=self.config.timeout
                )
            
            return self._process_response(response, form_url, time.time())
            
        except Exception as e:
            logger.error(f"Form handling error: {e}")
            result['error'] = f"Form processing failed: {str(e)}"
            return result
    
    def scrape_with_javascript_detection(self, url: str) -> Dict[str, Any]:
        """Detect if page requires JavaScript and provide appropriate response"""
        result = self.scrape_url(url)
        
        if not result['success']:
            return result
        
        try:
            from bs4 import BeautifulSoup
            
            soup = BeautifulSoup(result['content'], 'html.parser')
            
            # JavaScript detection indicators
            js_indicators = [
                # Common patterns that suggest JS requirement
                len(soup.find_all('script', src=True)) > 5,  # Many external scripts
                bool(soup.find(string=lambda text: 'javascript' in text.lower() if text else False)),
                bool(soup.find_all('noscript')),  # Noscript tags present
                len(soup.get_text(strip=True)) < 500,  # Very little content
                'react' in result['content'].lower(),  # React indicators
                'angular' in result['content'].lower(),  # Angular indicators
                'vue' in result['content'].lower(),  # Vue indicators
            ]
            
            js_score = sum(js_indicators)
            requires_js = js_score >= 3
            
            result['javascript_analysis'] = {
                'requires_javascript': requires_js,
                'confidence_score': js_score,
                'indicators_found': js_score,
                'recommendation': 'Use Selenium scraper' if requires_js else 'Requests scraper is sufficient'
            }
            
            if requires_js:
                result['warning'] = "This page likely requires JavaScript. Consider using Selenium-based scraping."
            
        except Exception as e:
            logger.error(f"JavaScript detection error: {e}")
        
        return result
    
    def benchmark_scraping_speed(self, urls: List[str], concurrent_levels: List[int] = None) -> Dict[str, Any]:
        """Benchmark scraping performance with different concurrency levels"""
        if concurrent_levels is None:
            concurrent_levels = [1, 2, 4, 8]
        
        benchmark_results = {}
        
        for level in concurrent_levels:
            logger.info(f"Benchmarking with {level} concurrent workers...")
            
            start_time = time.time()
            results = self.scrape_multiple_urls(urls, max_workers=level)
            end_time = time.time()
            
            # Calculate metrics
            total_time = end_time - start_time
            successful_requests = sum(1 for r in results if r['success'])
            failed_requests = len(results) - successful_requests
            avg_response_time = sum(r['processing_time'] for r in results) / len(results)
            
            benchmark_results[f'workers_{level}'] = {
                'total_time': total_time,
                'successful_requests': successful_requests,
                'failed_requests': failed_requests,
                'success_rate': (successful_requests / len(results)) * 100,
                'requests_per_second': len(results) / total_time,
                'average_response_time': avg_response_time
            }
        
        # Find optimal configuration
        best_config = max(
            benchmark_results.items(),
            key=lambda x: x[1]['requests_per_second'] * (x[1]['success_rate'] / 100)
        )
        
        benchmark_results['recommendation'] = {
            'optimal_workers': best_config[0],
            'optimal_rps': best_config[1]['requests_per_second'],
            'optimal_success_rate': best_config[1]['success_rate']
        }
        
        return benchmark_results
    
    def health_check(self) -> Dict[str, Any]:
        """Perform comprehensive health check of scraper"""
        health_status = {
            'timestamp': datetime.now().isoformat(),
            'overall_status': 'healthy',
            'checks': {}
        }
        
        # Test basic connectivity
        try:
            test_result = self.test_connection()
            health_status['checks']['connectivity'] = {
                'status': 'pass' if test_result['connection_success'] else 'fail',
                'response_time': test_result.get('response_time', 0),
                'details': test_result
            }
        except Exception as e:
            health_status['checks']['connectivity'] = {
                'status': 'fail',
                'error': str(e)
            }
        
        # Check session state
        session_info = self.get_session_info()
        health_status['checks']['session'] = {
            'status': 'pass',
            'request_count': session_info['request_count'],
            'cookies_count': session_info['cookies_count']
        }
        
        # Check proxy status
        if self.config.proxy or self.config.proxy_rotation:
            proxy_status = 'pass' if self._get_proxy() else 'fail'
            health_status['checks']['proxy'] = {
                'status': proxy_status,
                'current_proxy': self._get_proxy()
            }
        
        # Check memory usage (cache size)
        health_status['checks']['memory'] = {
            'status': 'pass',
            'cache_size': len(getattr(self, 'response_cache', {})),
            'robots_cache_size': len(self.robots_cache)
        }
        
        # Determine overall status
        failed_checks = [
            check for check in health_status['checks'].values() 
            if check['status'] == 'fail'
        ]
        
        if failed_checks:
            health_status['overall_status'] = 'unhealthy'
            health_status['failed_checks'] = len(failed_checks)
        
        return health_status

# Utility functions for creating configured scrapers
def create_fast_scraper() -> RequestsScraper:
    """Create scraper optimized for speed"""
    config = RequestsConfig(
        timeout=15,
        max_retries=2,
        rate_limit=0.1,
        pool_connections=20,
        pool_maxsize=40
    )
    return RequestsScraper(config)

def create_robust_scraper() -> RequestsScraper:
    """Create scraper optimized for reliability"""
    config = RequestsConfig(
        timeout=60,
        max_retries=5,
        backoff_factor=1.0,
        rate_limit=2.0,
        user_agent_rotation=True,
        respect_robots_txt=True
    )
    return RequestsScraper(config)

def create_stealth_scraper() -> RequestsScraper:
    """Create scraper optimized for avoiding detection"""
    config = RequestsConfig(
        timeout=30,
        max_retries=3,
        rate_limit=random.uniform(2.0, 5.0),
        user_agent_rotation=True,
        custom_headers={
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.9',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Sec-Fetch-User': '?1'
        }
    )
    return RequestsScraper(config)