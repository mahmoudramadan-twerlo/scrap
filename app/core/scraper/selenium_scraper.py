# app/core/scraper/selenium_scraper.py
import time
import logging
import json
from typing import Dict, List, Optional, Any, Union, Tuple
from dataclasses import dataclass
from pathlib import Path
import random
from datetime import datetime
import tempfile
import base64
from urllib.parse import urlparse, urljoin
import atexit
import weakref

# Selenium imports
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.firefox.options import Options as FirefoxOptions
from selenium.webdriver.chrome.service import Service as ChromeService
from selenium.webdriver.firefox.service import Service as FirefoxService
from selenium.common.exceptions import (
    TimeoutException, NoSuchElementException, ElementClickInterceptedException,
    StaleElementReferenceException, WebDriverException, ElementNotInteractableException
)

logger = logging.getLogger(__name__)

@dataclass
class SeleniumConfig:
    """Configuration for Selenium scraping"""
    browser: str = "chrome"  # chrome, firefox, edge
    headless: bool = True
    window_size: Tuple[int, int] = (1920, 1080)
    timeout: int = 30
    implicit_wait: int = 10
    page_load_timeout: int = 30
    
    # Performance settings
    disable_images: bool = True
    disable_css: bool = False
    disable_javascript: bool = False
    disable_plugins: bool = True
    disable_extensions: bool = True
    
    # Stealth settings
    disable_automation_flags: bool = True
    user_agent: Optional[str] = None
    proxy: Optional[str] = None
    
    # JavaScript settings
    enable_javascript: bool = True
    javascript_timeout: int = 15
    
    # Scrolling and interaction
    scroll_pause_time: float = 2.0
    scroll_attempts: int = 10
    smart_scroll: bool = True
    
    # Screenshot and debugging
    take_screenshots: bool = False
    screenshot_on_error: bool = True
    save_html_on_error: bool = True
    debug_mode: bool = False
    
    # Driver path (optional)
    driver_path: Optional[str] = None
    
    # Custom preferences
    custom_preferences: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.custom_preferences is None:
            self.custom_preferences = {}

class SeleniumScraper:
    """Advanced Selenium-based scraper with comprehensive error handling"""
    _instances = weakref.WeakSet()
    
    def __init__(self, config: SeleniumConfig = None):
        self.config = config or SeleniumConfig()
        self.driver = None
        self.current_url = None
        self.page_load_start_time = 0
        self.screenshots_dir = None
        self.error_logs = []
        self._instances.add(self)
        atexit.register(self._cleanup_on_exit)
        
        if self.config.take_screenshots or self.config.screenshot_on_error:
            self.screenshots_dir = Path("screenshots")
            self.screenshots_dir.mkdir(exist_ok=True)
        
        logger.info(f"SeleniumScraper initialized with {self.config.browser} browser")
    
    @classmethod
    def _cleanup_on_exit(cls):
        """Cleanup all instances on program exit"""
        for instance in list(cls._instances):
            try:
                instance.stop_driver()
            except:
                pass
            
    def _create_driver(self):
        """Create and configure WebDriver instance"""
        try:
            if self.config.browser.lower() == "chrome":
                return self._create_chrome_driver()
            elif self.config.browser.lower() == "firefox":
                return self._create_firefox_driver()
            else:
                raise ValueError(f"Unsupported browser: {self.config.browser}")
                
        except Exception as e:
            logger.error(f"Failed to create WebDriver: {e}")
            raise
    
    def _create_chrome_driver(self):
        """Create Chrome WebDriver with optimized settings"""
        options = ChromeOptions()
        
        # Basic settings
        if self.config.headless:
            options.add_argument('--headless=new')
        
        options.add_argument(f'--window-size={self.config.window_size[0]},{self.config.window_size[1]}')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-gpu')
        
        # Performance optimizations
        if self.config.disable_images:
            prefs = {"profile.managed_default_content_settings.images": 2}
            options.add_experimental_option("prefs", prefs)
        
        if self.config.disable_css:
            options.add_argument('--disable-css')
        
        if self.config.disable_javascript:
            options.add_argument('--disable-javascript')
            
        if self.config.disable_plugins:
            options.add_argument('--disable-plugins')
            
        if self.config.disable_extensions:
            options.add_argument('--disable-extensions')
        
        # Additional performance flags
        options.add_argument('--disable-background-timer-throttling')
        options.add_argument('--disable-backgrounding-occluded-windows')
        options.add_argument('--disable-renderer-backgrounding')
        options.add_argument('--disable-features=TranslateUI')
        options.add_argument('--disable-default-apps')
        options.add_argument('--no-first-run')
        options.add_argument('--no-default-browser-check')
        options.add_argument('--disable-component-update')
        
        # Stealth settings
        if self.config.disable_automation_flags:
            options.add_argument('--disable-blink-features=AutomationControlled')
            options.add_experimental_option("excludeSwitches", ["enable-automation"])
            options.add_experimental_option('useAutomationExtension', False)
        
        # User agent
        if self.config.user_agent:
            options.add_argument(f'--user-agent={self.config.user_agent}')
        
        # Proxy
        if self.config.proxy:
            options.add_argument(f'--proxy-server={self.config.proxy}')
        
        # Custom preferences
        if self.config.custom_preferences:
            options.add_experimental_option("prefs", self.config.custom_preferences)
        
        # Create service
        service = None
        if self.config.driver_path:
            service = ChromeService(self.config.driver_path)
        
        # Create driver
        driver = webdriver.Chrome(service=service, options=options)
        
        # Configure timeouts
        driver.implicitly_wait(self.config.implicit_wait)
        driver.set_page_load_timeout(self.config.page_load_timeout)
        
        # Execute stealth scripts
        if self.config.disable_automation_flags:
            driver.execute_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
            )
            
        return driver
    
    def _create_firefox_driver(self):
        """Create Firefox WebDriver with optimized settings"""
        options = FirefoxOptions()
        
        if self.config.headless:
            options.add_argument('--headless')
        
        # Set window size
        options.add_argument(f'--width={self.config.window_size[0]}')
        options.add_argument(f'--height={self.config.window_size[1]}')
        
        # Performance settings
        if self.config.disable_images:
            options.set_preference("permissions.default.image", 2)
        
        if self.config.disable_css:
            options.set_preference("permissions.default.stylesheet", 2)
        
        if self.config.disable_javascript:
            options.set_preference("javascript.enabled", False)
        
        # User agent
        if self.config.user_agent:
            options.set_preference("general.useragent.override", self.config.user_agent)
        
        # Proxy
        if self.config.proxy:
            proxy_parts = self.config.proxy.split(':')
            if len(proxy_parts) >= 2:
                options.set_preference("network.proxy.type", 1)
                options.set_preference("network.proxy.http", proxy_parts[0])
                options.set_preference("network.proxy.http_port", int(proxy_parts[1]))
                options.set_preference("network.proxy.ssl", proxy_parts[0])
                options.set_preference("network.proxy.ssl_port", int(proxy_parts[1]))
        
        # Custom preferences
        for key, value in self.config.custom_preferences.items():
            options.set_preference(key, value)
        
        # Create service
        service = None
        if self.config.driver_path:
            service = FirefoxService(self.config.driver_path)
        
        # Create driver
        driver = webdriver.Firefox(service=service, options=options)
        
        # Configure timeouts
        driver.implicitly_wait(self.config.implicit_wait)
        driver.set_page_load_timeout(self.config.page_load_timeout)
        
        return driver
    
    def start_driver(self):
        """Start WebDriver session"""
        if self.driver:
            logger.warning("Driver already started")
            return
        
        try:
            self.driver = self._create_driver()
            logger.info("WebDriver session started successfully")
        except Exception as e:
            logger.error(f"Failed to start WebDriver: {e}")
            raise
    
    def stop_driver(self):
        """Stop WebDriver session"""
        if self.driver:
            try:
                self.driver.quit()
                self.driver = None
                logger.info("WebDriver session stopped")
            except Exception as e:
                logger.error(f"Error stopping WebDriver: {e}")
            finally:
                self.driver = None  
    
    def __del__(self):
        """Destructor to ensure driver cleanup"""
        try:
            self.stop_driver()
        except:
            pass
    
    def scrape_url(self, url: str, wait_conditions: List[str] = None, 
                  custom_actions: List[Dict] = None) -> Dict[str, Any]:
        """Scrape a single URL with comprehensive handling"""
        if not self.driver:
            self.start_driver()
        
        start_time = time.time()
        result = {
            'url': url,
            'timestamp': datetime.now().isoformat(),
            'success': False,
            'processing_time': 0,
            'content': None,
            'metadata': {}
        }
        
        try:
            logger.info(f"Scraping URL: {url}")
            self.current_url = url
            self.page_load_start_time = time.time()
            
            # Navigate to URL
            self.driver.get(url)
            
            # Wait for page load
            self._wait_for_page_load(wait_conditions)
            
            # Handle popups and overlays
            self._handle_popups()
            
            # Perform custom actions
            if custom_actions:
                self._perform_custom_actions(custom_actions)
            
            # Smart scrolling to load dynamic content
            if self.config.smart_scroll:
                self._smart_scroll()
            
            # Extract page data
            page_data = self._extract_page_data()
            
            # Take screenshot if configured
            if self.config.take_screenshots:
                screenshot_path = self._take_screenshot()
                page_data['screenshot_path'] = screenshot_path
            
            result.update({
                'success': True,
                'final_url': self.driver.current_url,
                'content': page_data,
                'processing_time': time.time() - start_time,
                'metadata': self._get_page_metadata()
            })
            
            logger.info(f"Successfully scraped: {url}")
            
        except Exception as e:
            error_msg = str(e)
            logger.error(f"Error scraping {url}: {error_msg}")
            
            result.update({
                'success': False,
                'error': error_msg,
                'processing_time': time.time() - start_time
            })
            
            # Take screenshot on error
            if self.config.screenshot_on_error:
                try:
                    screenshot_path = self._take_screenshot(suffix="_error")
                    result['error_screenshot'] = screenshot_path
                except:
                    pass
            
            # Save HTML on error
            if self.config.save_html_on_error:
                try:
                    html_path = self._save_page_html(suffix="_error")
                    result['error_html'] = html_path
                except:
                    pass
        
        return result
    
    def _wait_for_page_load(self, wait_conditions: List[str] = None):
        """Wait for page to fully load with multiple conditions"""
        wait = WebDriverWait(self.driver, self.config.timeout)
        
        # Default wait conditions
        default_conditions = [
            "return document.readyState === 'complete'",
            "return jQuery != undefined ? jQuery.active == 0 : true",
            "return typeof angular != 'undefined' ? angular.element(document).injector().get('$http').pendingRequests.length === 0 : true"
        ]
        
        conditions_to_check = wait_conditions if wait_conditions else default_conditions
        
        for condition in conditions_to_check:
            try:
                if condition.startswith("return "):
                    # JavaScript condition
                    wait.until(lambda driver: driver.execute_script(condition))
                else:
                    # CSS selector condition
                    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, condition)))
            except TimeoutException:
                logger.debug(f"Timeout waiting for condition: {condition}")
                continue
            except Exception as e:
                logger.debug(f"Error checking condition {condition}: {e}")
                continue
        
        # Additional wait for dynamic content
        time.sleep(2)
    
    def _handle_popups(self):
        """Handle common popups, cookie banners, and overlays"""
        popup_selectors = [
            # Cookie banners
            '[data-testid*="cookie"] button',
            '.cookie-banner button',
            '.cookie-consent button',
            '.gdpr-banner button',
            '#cookie-banner button',
            
            # General popups
            '.popup-close',
            '.modal-close',
            '.overlay-close',
            '.close-button',
            '.dialog-close',
            
            # Common close patterns
            'button[class*="close"]',
            'span[class*="close"]',
            'div[class*="close"]',
            '[aria-label*="close"]',
            '[aria-label*="Close"]',
            '[title*="close"]',
            '[title*="Close"]',
            
            # Accept/Dismiss buttons
            'button:contains("Accept")',
            'button:contains("OK")',
            'button:contains("Dismiss")',
            'button:contains("Got it")',
            
            # Newsletter popups
            '.newsletter-popup .close',
            '.signup-modal .close',
            '.email-signup-close'
        ]
        
        for selector in popup_selectors:
            try:
                elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                for element in elements:
                    if element.is_displayed() and element.is_enabled():
                        try:
                            # Try JavaScript click first
                            self.driver.execute_script("arguments[0].click();", element)
                            logger.debug(f"Closed popup with selector: {selector}")
                            time.sleep(1)
                            break
                        except:
                            try:
                                # Fallback to ActionChains
                                ActionChains(self.driver).move_to_element(element).click().perform()
                                logger.debug(f"Closed popup with ActionChains: {selector}")
                                time.sleep(1)
                                break
                            except:
                                continue
            except Exception as e:
                logger.debug(f"Error handling popup with selector {selector}: {e}")
                continue
    
    def _perform_custom_actions(self, actions: List[Dict]):
        """Perform custom actions on the page"""
        for action in actions:
            try:
                action_type = action.get('type')
                
                if action_type == 'click':
                    self._click_element(action.get('selector'), action.get('wait_after', 1))
                    
                elif action_type == 'type':
                    self._type_text(action.get('selector'), action.get('text'), action.get('clear', True))
                    
                elif action_type == 'scroll':
                    self._scroll_to_element(action.get('selector'))
                    
                elif action_type == 'wait':
                    time.sleep(action.get('duration', 2))
                    
                elif action_type == 'execute_script':
                    self.driver.execute_script(action.get('script'))
                    
                elif action_type == 'wait_for_element':
                    WebDriverWait(self.driver, action.get('timeout', 10)).until(
                        EC.presence_of_element_located((By.CSS_SELECTOR, action.get('selector')))
                    )
                    
                logger.debug(f"Performed action: {action_type}")
                
            except Exception as e:
                logger.warning(f"Failed to perform action {action}: {e}")
    
    def _click_element(self, selector: str, wait_after: float = 1):
        """Click element with error handling"""
        element = WebDriverWait(self.driver, 10).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, selector))
        )
        
        # Try multiple click methods
        click_methods = [
            lambda: element.click(),
            lambda: self.driver.execute_script("arguments[0].click();", element),
            lambda: ActionChains(self.driver).move_to_element(element).click().perform()
        ]
        
        for method in click_methods:
            try:
                method()
                time.sleep(wait_after)
                return
            except Exception as e:
                logger.debug(f"Click method failed: {e}")
                continue
        
        raise Exception(f"Failed to click element: {selector}")
    
    def _type_text(self, selector: str, text: str, clear: bool = True):
        """Type text into element"""
        element = WebDriverWait(self.driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, selector))
        )
        
        if clear:
            element.clear()
        
        element.send_keys(text)
    
    def _scroll_to_element(self, selector: str):
        """Scroll to specific element"""
        element = self.driver.find_element(By.CSS_SELECTOR, selector)
        self.driver.execute_script("arguments[0].scrollIntoView(true);", element)
        time.sleep(1)
    
    def _smart_scroll(self):
        """Intelligent scrolling to load dynamic content"""
        last_height = self.driver.execute_script("return document.body.scrollHeight")
        attempts = 0
        
        while attempts < self.config.scroll_attempts:
            # Scroll down in steps
            scroll_step = last_height // 3
            for i in range(3):
                scroll_position = scroll_step * (i + 1)
                self.driver.execute_script(f"window.scrollTo(0, {scroll_position});")
                time.sleep(self.config.scroll_pause_time / 3)
            
            # Wait for content to load
            time.sleep(self.config.scroll_pause_time)
            
            # Check if new content loaded
            new_height = self.driver.execute_script("return document.body.scrollHeight")
            
            if new_height == last_height:
                # Try clicking load more buttons
                if self._click_load_more_buttons():
                    # Check height again after clicking
                    final_height = self.driver.execute_script("return document.body.scrollHeight")
                    if final_height == last_height:
                        break
                    new_height = final_height
                else:
                    break
            
            last_height = new_height
            attempts += 1
        
        # Scroll back to top for consistent state
        self.driver.execute_script("window.scrollTo(0, 0);")
        time.sleep(1)
    
    def _click_load_more_buttons(self) -> bool:
        """Click load more buttons if present"""
        load_more_selectors = [
            'button[class*="load-more"]',
            'button[class*="show-more"]',
            'a[class*="load-more"]',
            'a[class*="show-more"]',
            'button:contains("Load More")',
            'button:contains("Show More")',
            'button:contains("See More")',
            '[data-testid*="load-more"]',
            '[data-action*="load"]',
            '.load-more-btn',
            '.show-more-btn'
        ]
        
        for selector in load_more_selectors:
            try:
                elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                for element in elements:
                    if element.is_displayed() and element.is_enabled():
                        self.driver.execute_script("arguments[0].click();", element)
                        time.sleep(3)  # Wait for content to load
                        return True
            except Exception as e:
                logger.debug(f"Error clicking load more button {selector}: {e}")
                continue
        
        return False
    
    def _extract_page_data(self) -> Dict[str, Any]:
        """Extract comprehensive page data"""
        try:
            # Get page source
            html_content = self.driver.page_source
            
            # Basic page info
            page_data = {
                'html_content': html_content,
                'title': self.driver.title,
                'url': self.driver.current_url,
                'page_source_length': len(html_content)
            }
            
            # Extract using BeautifulSoup for consistency
            try:
                from bs4 import BeautifulSoup
                soup = BeautifulSoup(html_content, 'html.parser')
                
                # Remove unwanted elements for text extraction
                for script in soup(["script", "style", "nav", "header", "footer"]):
                    script.decompose()
                
                # Extract main text
                main_text = self._extract_main_text(soup)
                page_data.update({
                    'main_text': main_text,
                    'word_count': len(main_text.split()) if main_text else 0,
                    'text_length': len(main_text) if main_text else 0
                })
                
                # Extract headings
                headings = []
                for level in range(1, 7):
                    for heading in soup.find_all(f'h{level}'):
                        headings.append({
                            'level': level,
                            'text': heading.get_text(strip=True)
                        })
                page_data['headings'] = headings
                
                # Extract links
                links = []
                for link in soup.find_all('a', href=True):
                    href = urljoin(self.driver.current_url, link['href'])
                    links.append({
                        'url': href,
                        'text': link.get_text(strip=True),
                        'title': link.get('title', '')
                    })
                page_data['links'] = links
                
                # Extract images
                images = []
                for img in soup.find_all('img'):
                    src = img.get('src', '')
                    if src:
                        src = urljoin(self.driver.current_url, src)
                        images.append({
                            'url': src,
                            'alt': img.get('alt', ''),
                            'title': img.get('title', '')
                        })
                page_data['images'] = images
                
                # Detect language
                if main_text and len(main_text) > 100:
                    page_data['language'] = self._detect_language(main_text)
                
            except ImportError:
                logger.warning("BeautifulSoup not available, using basic extraction")
                page_data['main_text'] = self._extract_text_selenium()
            
            return page_data
            
        except Exception as e:
            logger.error(f"Error extracting page data: {e}")
            return {'error': str(e)}
    
    def _extract_main_text(self, soup) -> str:
        """Extract main content text"""
        # Try common content selectors
        content_selectors = [
            'main', '[role="main"]', '.main-content', '.content',
            'article', '.article', '.post-content', '.entry-content',
            '.page-content', '.body-content'
        ]
        
        for selector in content_selectors:
            element = soup.select_one(selector)
            if element:
                return element.get_text(strip=True, separator=' ')
        
        # Fallback to body
        body = soup.find('body')
        if body:
            return body.get_text(strip=True, separator=' ')
        
        return soup.get_text(strip=True, separator=' ')
    
    def _extract_text_selenium(self) -> str:
        """Extract text using Selenium when BeautifulSoup is not available"""
        try:
            # Try to get main content
            main_selectors = ['main', 'article', '.content', '.main-content']
            
            for selector in main_selectors:
                try:
                    element = self.driver.find_element(By.CSS_SELECTOR, selector)
                    return element.text
                except NoSuchElementException:
                    continue
            
            # Fallback to body
            body = self.driver.find_element(By.TAG_NAME, 'body')
            return body.text
            
        except Exception as e:
            logger.error(f"Error extracting text with Selenium: {e}")
            return ""
    
    def _detect_language(self, text: str) -> str:
        """Detect language of extracted text"""
        try:
            from langdetect import detect
            if len(text) > 100:
                return detect(text)
        except ImportError:
            logger.debug("langdetect not available")
        except Exception as e:
            logger.debug(f"Language detection failed: {e}")
        
        return 'en'  # Default to English
    
    def _get_page_metadata(self) -> Dict[str, Any]:
        """Get additional page metadata"""
        metadata = {
            'load_time': time.time() - self.page_load_start_time,
            'final_url': self.driver.current_url,
            'page_title': self.driver.title
        }
        
        try:
            # Get viewport size
            viewport_size = self.driver.execute_script(
                "return {width: window.innerWidth, height: window.innerHeight};"
            )
            metadata['viewport_size'] = viewport_size
            
            # Get scroll dimensions
            scroll_info = self.driver.execute_script("""
                return {
                    scrollHeight: document.body.scrollHeight,
                    scrollWidth: document.body.scrollWidth,
                    clientHeight: document.documentElement.clientHeight,
                    clientWidth: document.documentElement.clientWidth
                };
            """)
            metadata['page_dimensions'] = scroll_info
            
            # Get performance metrics if available
            try:
                performance = self.driver.execute_script(
                    "return window.performance.timing;"
                )
                if performance:
                    metadata['performance_timing'] = performance
            except:
                pass
            
        except Exception as e:
            logger.debug(f"Error collecting metadata: {e}")
        
        return metadata
    
    def _take_screenshot(self, suffix: str = "") -> str:
        """Take screenshot of current page"""
        try:
            if not self.screenshots_dir:
                return None
            
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            domain = urlparse(self.current_url).netloc.replace('.', '_')
            filename = f"{domain}_{timestamp}{suffix}.png"
            screenshot_path = self.screenshots_dir / filename
            
            success = self.driver.save_screenshot(str(screenshot_path))
            if success:
                logger.debug(f"Screenshot saved: {screenshot_path}")
                return str(screenshot_path)
            
        except Exception as e:
            logger.error(f"Failed to take screenshot: {e}")
        
        return None
    
    def _save_page_html(self, suffix: str = "") -> str:
        """Save current page HTML"""
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            domain = urlparse(self.current_url).netloc.replace('.', '_')
            filename = f"{domain}_{timestamp}{suffix}.html"
            html_path = self.screenshots_dir / filename
            
            with open(html_path, 'w', encoding='utf-8') as f:
                f.write(self.driver.page_source)
            
            logger.debug(f"HTML saved: {html_path}")
            return str(html_path)
            
        except Exception as e:
            logger.error(f"Failed to save HTML: {e}")
            return None
    
    def scrape_multiple_urls(self, urls: List[str], **kwargs) -> List[Dict[str, Any]]:
        """Scrape multiple URLs sequentially"""
        results = []
        
        try:
            self.start_driver()
            
            for i, url in enumerate(urls):
                logger.info(f"Scraping URL {i+1}/{len(urls)}: {url}")
                
                result = self.scrape_url(url, **kwargs)
                results.append(result)
                
                # Add delay between requests
                if i < len(urls) - 1:
                    delay = random.uniform(2, 5)
                    time.sleep(delay)
            
        except Exception as e:
            logger.error(f"Error in batch scraping: {e}")
        finally:
            self.stop_driver()
        
        return results
    
    def execute_custom_javascript(self, script: str) -> Any:
        """Execute custom JavaScript and return result"""
        try:
            return self.driver.execute_script(script)
        except Exception as e:
            logger.error(f"JavaScript execution failed: {e}")
            return None
    
    def wait_for_element(self, selector: str, timeout: int = None) -> bool:
        """Wait for element to be present"""
        timeout = timeout or self.config.timeout
        try:
            WebDriverWait(self.driver, timeout).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, selector))
            )
            return True
        except TimeoutException:
            return False
    
    def get_element_attributes(self, selector: str) -> Dict[str, str]:
        """Get all attributes of an element"""
        try:
            element = self.driver.find_element(By.CSS_SELECTOR, selector)
            return self.driver.execute_script("""
                var items = {};
                for (index = 0; index < arguments[0].attributes.length; ++index) {
                    items[arguments[0].attributes[index].name] = arguments[0].attributes[index].value;
                }
                return items;
            """, element)
        except Exception as e:
            logger.error(f"Error getting element attributes: {e}")
            return {}
    
    def get_browser_logs(self) -> List[Dict]:
        """Get browser console logs"""
        try:
            logs = self.driver.get_log('browser')
            return [{'level': log['level'], 'message': log['message'], 'timestamp': log['timestamp']} for log in logs]
        except Exception as e:
            logger.debug(f"Could not retrieve browser logs: {e}")
            return []
    
    def simulate_human_behavior(self, actions: int = 3):
        """Simulate human-like browsing behavior"""
        human_actions = [
            lambda: self.driver.execute_script("window.scrollBy(0, Math.floor(Math.random() * 300) + 100);"),
            lambda: time.sleep(random.uniform(1, 3)),
            lambda: self.driver.execute_script("window.scrollBy(0, -Math.floor(Math.random() * 200) - 50);"),
            lambda: ActionChains(self.driver).move_by_offset(
                random.randint(-50, 50), random.randint(-50, 50)
            ).perform()
        ]
        
        for _ in range(actions):
            try:
                action = random.choice(human_actions)
                action()
                time.sleep(random.uniform(0.5, 2))
            except Exception as e:
                logger.debug(f"Error in human simulation: {e}")
    
    def health_check(self) -> Dict[str, Any]:
        """Perform health check of Selenium setup"""
        health_status = {
            'timestamp': datetime.now().isoformat(),
            'driver_status': 'not_initialized',
            'browser': self.config.browser,
            'checks': {}
        }
        
        try:
            # Check if driver can be created
            if not self.driver:
                self.start_driver()
            
            health_status['driver_status'] = 'initialized'
            
            # Test basic navigation
            test_url = "data:text/html,<html><body><h1>Health Check</h1></body></html>"
            self.driver.get(test_url)
            
            # Check if we can find elements
            title = self.driver.find_element(By.TAG_NAME, 'h1').text
            health_status['checks']['navigation'] = {
                'status': 'pass' if title == 'Health Check' else 'fail',
                'details': f'Found title: {title}'
            }
            
            # Check JavaScript execution
            js_result = self.driver.execute_script("return 'JavaScript working';")
            health_status['checks']['javascript'] = {
                'status': 'pass' if js_result == 'JavaScript working' else 'fail',
                'details': js_result
            }
            
            # Check screenshot capability
            if self.config.take_screenshots:
                screenshot_success = bool(self._take_screenshot(suffix="_health_check"))
                health_status['checks']['screenshots'] = {
                    'status': 'pass' if screenshot_success else 'fail'
                }
            
            health_status['overall_status'] = 'healthy'
            
        except Exception as e:
            health_status['overall_status'] = 'unhealthy'
            health_status['error'] = str(e)
            logger.error(f"Health check failed: {e}")
        
        return health_status
    
    def __enter__(self):
        """Context manager entry"""
        self.start_driver()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        self.stop_driver()

# Utility functions for creating configured scrapers
def create_fast_selenium_scraper() -> SeleniumScraper:
    """Create Selenium scraper optimized for speed"""
    config = SeleniumConfig(
        headless=True,
        disable_images=True,
        disable_css=True,
        disable_plugins=True,
        timeout=15,
        scroll_attempts=5,
        smart_scroll=False
    )
    return SeleniumScraper(config)

def create_comprehensive_selenium_scraper() -> SeleniumScraper:
    """Create Selenium scraper for comprehensive data extraction"""
    config = SeleniumConfig(
        headless=True,
        timeout=30,
        scroll_attempts=10,
        smart_scroll=True,
        take_screenshots=True,
        javascript_timeout=20
    )
    return SeleniumScraper(config)

def create_stealth_selenium_scraper() -> SeleniumScraper:
    """Create Selenium scraper optimized for stealth"""
    config = SeleniumConfig(
        headless=True,
        disable_automation_flags=True,
        user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        timeout=45,
        scroll_pause_time=3.0,
        custom_preferences={
            'profile.default_content_setting_values.notifications': 2,
            'profile.default_content_settings.popups': 0,
            'profile.managed_default_content_settings.images': 2
        }
    )
    return SeleniumScraper(config)