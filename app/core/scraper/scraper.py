# app/core/scraper/scraper.py
import requests
from bs4 import BeautifulSoup
import os
import time
import json
from urllib.parse import urljoin, urlparse, parse_qs
import re
import hashlib
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.common.keys import Keys
from selenium.common.exceptions import TimeoutException, NoSuchElementException, ElementClickInterceptedException
import logging
from random import choice, uniform
import yaml
from dataclasses import dataclass, asdict
from typing import Dict, List, Set, Optional, Union, Tuple
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import signal
import sys
from urllib.robotparser import RobotFileParser
import tldextract
from fake_useragent import UserAgent
import nltk
from langdetect import detect, DetectorFactory
import mimetypes
import pickle
from getpass import getpass
import gzip
import shutil
from pathlib import Path
import sqlite3
from datetime import datetime

# Set seed for consistent language detection
DetectorFactory.seed = 0

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

@dataclass
class LoginConfig:
    """Configuration for login handling"""
    enabled: bool = False
    login_url: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    username_field: str = "username"
    password_field: str = "password"
    submit_button: str = "submit"
    login_check_url: Optional[str] = None
    success_indicators: List[str] = None
    failure_indicators: List[str] = None
    pre_login_actions: List[Dict] = None
    post_login_actions: List[Dict] = None
    session_duration: int = 3600  # 1 hour
    save_session: bool = True
    two_factor_enabled: bool = False
    captcha_handling: bool = False
    
    def __post_init__(self):
        if self.success_indicators is None:
            self.success_indicators = ["dashboard", "profile", "logout", "welcome"]
        if self.failure_indicators is None:
            self.failure_indicators = ["error", "invalid", "incorrect", "failed"]
        if self.pre_login_actions is None:
            self.pre_login_actions = []
        if self.post_login_actions is None:
            self.post_login_actions = []

@dataclass
class ScrapingConfig:
    """Configuration class for scraping settings"""
    base_url: str
    max_pages: int = 1000
    delay_min: float = 1.0
    delay_max: float = 5.0
    use_selenium: bool = True
    prioritize_language: Optional[str] = None
    respect_robots: bool = True
    max_workers: int = 3
    timeout: int = 30
    download_media: bool = False
    follow_redirects: bool = True
    custom_selectors: Dict = None
    exclude_patterns: List[str] = None
    include_patterns: List[str] = None
    depth_limit: int = 10
    login_config: LoginConfig = None
    proxy: Optional[str] = None
    user_agent_rotation: bool = True
    handle_cookies: bool = True
    javascript_timeout: int = 15
    scroll_attempts: int = 10
    output_format: str = "json"
    compress_output: bool = False
    save_screenshots: bool = False
    save_html: bool = True
    website_specific: Dict = None
    # saving options
    save_frequency: int = 5  # Save every N pages
    resume_on_restart: bool = True
    backup_interval: int = 50  # Create backup every N pages
    
    def __post_init__(self):
        if self.custom_selectors is None:
            self.custom_selectors = {}
        if self.exclude_patterns is None:
            self.exclude_patterns = []
        if self.include_patterns is None:
            self.include_patterns = []
        if self.login_config is None:
            self.login_config = LoginConfig()
        if self.website_specific is None:
            self.website_specific = {}

class ScrapingDatabase:
    """SQLite database for tracking scraping progress"""
    
    def __init__(self, db_path):
        self.db_path = db_path
        self.init_database()
    
    def init_database(self):
        """Initialize the database with required tables"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            
            # URLs table to track progress
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS scraped_urls (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT UNIQUE NOT NULL,
                    status TEXT NOT NULL,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    file_path TEXT,
                    retry_count INTEGER DEFAULT 0,
                    error_message TEXT,
                    content_hash TEXT,
                    page_size INTEGER,
                    language TEXT,
                    title TEXT
                )
            ''')
            
            # Queue table for URLs to scrape
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS url_queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT UNIQUE NOT NULL,
                    priority INTEGER DEFAULT 0,
                    discovered_from TEXT,
                    depth INTEGER DEFAULT 0,
                    added_timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Session info table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS session_info (
                    key TEXT PRIMARY KEY,
                    value TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            conn.commit()
    
    def add_url_to_queue(self, url, discovered_from=None, depth=0, priority=0):
        """Add URL to scraping queue"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR IGNORE INTO url_queue 
                    (url, priority, discovered_from, depth) 
                    VALUES (?, ?, ?, ?)
                ''', (url, priority, discovered_from, depth))
                conn.commit()
                return cursor.rowcount > 0
        except Exception as e:
            logging.error(f"Error adding URL to queue: {e}")
            return False
    
    def get_next_urls(self, limit=10):
        """Get next URLs to scrape from queue"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT url, depth FROM url_queue 
                    WHERE url NOT IN (SELECT url FROM scraped_urls WHERE status IN ('completed', 'failed'))
                    ORDER BY priority DESC, id ASC 
                    LIMIT ?
                ''', (limit,))
                return cursor.fetchall()
        except Exception as e:
            logging.error(f"Error getting URLs from queue: {e}")
            return []
    
    def mark_url_completed(self, url, file_path, content_hash, page_size, language, title):
        """Mark URL as successfully scraped"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO scraped_urls 
                    (url, status, file_path, content_hash, page_size, language, title) 
                    VALUES (?, 'completed', ?, ?, ?, ?, ?)
                ''', (url, file_path, content_hash, page_size, language, title))
                
                # Remove from queue
                cursor.execute('DELETE FROM url_queue WHERE url = ?', (url,))
                conn.commit()
        except Exception as e:
            logging.error(f"Error marking URL completed: {e}")
    
    def mark_url_failed(self, url, error_message, retry_count=0):
        """Mark URL as failed"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO scraped_urls 
                    (url, status, error_message, retry_count) 
                    VALUES (?, 'failed', ?, ?)
                ''', (url, error_message, retry_count))
                conn.commit()
        except Exception as e:
            logging.error(f"Error marking URL failed: {e}")
    
    def get_scraping_stats(self):
        """Get scraping statistics"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                cursor.execute("SELECT COUNT(*) FROM scraped_urls WHERE status = 'completed'")
                completed = cursor.fetchone()[0]
                
                cursor.execute("SELECT COUNT(*) FROM scraped_urls WHERE status = 'failed'")
                failed = cursor.fetchone()[0]
                
                cursor.execute("SELECT COUNT(*) FROM url_queue")
                queued = cursor.fetchone()[0]
                
                cursor.execute("SELECT SUM(page_size) FROM scraped_urls WHERE status = 'completed'")
                total_size = cursor.fetchone()[0] or 0
                
                return {
                    'completed': completed,
                    'failed': failed,
                    'queued': queued,
                    'total_size': total_size,
                    'success_rate': (completed / (completed + failed)) * 100 if (completed + failed) > 0 else 0
                }
        except Exception as e:
            logging.error(f"Error getting stats: {e}")
            return {}
    
    def is_url_scraped(self, url):
        """Check if URL has already been scraped"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT status FROM scraped_urls WHERE url = ?", (url,)
                )
                result = cursor.fetchone()
                return result[0] if result else None
        except Exception as e:
            logging.error(f"Error checking URL status: {e}")
            return None

class IncrementalSaver:
    """Handle incremental saving of scraped data"""
    
    def __init__(self, output_dir, save_frequency=5):
        self.output_dir = Path(output_dir)
        self.save_frequency = save_frequency
        self.pages_since_save = 0
        self.json_dir = self.output_dir / 'json'
        self.html_dir = self.output_dir / 'html'
        
        # Create directories
        self.json_dir.mkdir(parents=True, exist_ok=True)
        self.html_dir.mkdir(parents=True, exist_ok=True)
        
        # Track saved files
        self.saved_files = []
        self.current_batch = []
    
    def save_page_data(self, page_data, filename_base):
        """Save individual page data immediately"""
        try:
            # Save JSON data
            json_data = page_data.copy()
            if 'html_content' in json_data:
                del json_data['html_content']
            
            json_file = self.json_dir / f'{filename_base}.json'
            with open(json_file, 'w', encoding='utf-8') as f:
                json.dump(json_data, f, ensure_ascii=False, indent=2, default=str)
            
            # Save HTML content if available
            html_file = None
            if page_data.get('html_content'):
                html_file = self.html_dir / f'{filename_base}.html'
                with open(html_file, 'w', encoding='utf-8') as f:
                    f.write(page_data['html_content'])
            
            # Track saved files
            file_info = {
                'json_file': str(json_file),
                'html_file': str(html_file) if html_file else None,
                'url': page_data['url'],
                'timestamp': time.time(),
                'filename_base': filename_base
            }
            
            self.saved_files.append(file_info)
            self.current_batch.append(file_info)
            self.pages_since_save += 1
            
            # Auto-save batch metadata
            if self.pages_since_save >= self.save_frequency:
                self.save_batch_metadata()
                self.pages_since_save = 0
                self.current_batch = []
            
            return file_info
            
        except Exception as e:
            logging.error(f"Error saving page data: {e}")
            return None
    
    def save_batch_metadata(self):
        """Save metadata for current batch"""
        if not self.current_batch:
            return
        
        try:
            batch_file = self.output_dir / f'batch_{int(time.time())}.json'
            batch_data = {
                'timestamp': time.time(),
                'batch_size': len(self.current_batch),
                'files': self.current_batch
            }
            
            with open(batch_file, 'w', encoding='utf-8') as f:
                json.dump(batch_data, f, ensure_ascii=False, indent=2)
            
            logging.info(f"Saved batch metadata: {len(self.current_batch)} files")
            
        except Exception as e:
            logging.error(f"Error saving batch metadata: {e}")
    
    def create_backup(self, backup_name=None):
        """Create backup of current progress"""
        try:
            if not backup_name:
                backup_name = f"backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            
            backup_dir = self.output_dir / 'backups' / backup_name
            backup_dir.mkdir(parents=True, exist_ok=True)
            
            # Copy JSON and HTML directories
            if self.json_dir.exists():
                shutil.copytree(self.json_dir, backup_dir / 'json', dirs_exist_ok=True)
            
            if self.html_dir.exists():
                shutil.copytree(self.html_dir, backup_dir / 'html', dirs_exist_ok=True)
            
            # Save backup metadata
            backup_info = {
                'created': time.time(),
                'files_count': len(self.saved_files),
                'json_files': len(list(self.json_dir.glob('*.json'))),
                'html_files': len(list(self.html_dir.glob('*.html')))
            }
            
            with open(backup_dir / 'backup_info.json', 'w') as f:
                json.dump(backup_info, f, indent=2)
            
            logging.info(f"Created backup: {backup_dir}")
            return backup_dir
            
        except Exception as e:
            logging.error(f"Error creating backup: {e}")
            return None
    
    def get_progress_summary(self):
        """Get current progress summary"""
        return {
            'total_files': len(self.saved_files),
            'json_files': len(list(self.json_dir.glob('*.json'))),
            'html_files': len(list(self.html_dir.glob('*.html'))),
            'last_save': max([f['timestamp'] for f in self.saved_files]) if self.saved_files else None,
            'output_dir': str(self.output_dir)
        }

class AdaptiveWebScraper:
    """web scraper with incremental saving and better error handling"""
    
    def __init__(self, config: ScrapingConfig):
        self.config = config
        self.base_url = config.base_url.rstrip('/')
        self.domain = self.extract_domain(self.base_url)
        
        # Setup output directory
        self.output_dir = Path('scraped_content') / self.domain['domain']
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # Initialize database and saver
        db_path = self.output_dir / 'scraping.db'
        self.db = ScrapingDatabase(str(db_path))
        self.saver = IncrementalSaver(self.output_dir, self.config.save_frequency)
        
        # Initialize other components
        self.session = requests.Session()
        self.ua = UserAgent()
        self.update_session_config()
        
        # Selenium setup
        self.driver = None
        if self.config.use_selenium:
            self.setup_selenium()
        
        # Setup graceful shutdown
        signal.signal(signal.SIGINT, self.graceful_shutdown)
        signal.signal(signal.SIGTERM, self.graceful_shutdown)
        
        # Statistics
        self.start_time = time.time()
        self.pages_scraped = 0
        self.last_backup_time = time.time()
    
    def extract_domain(self, url):
        """Extract domain information"""
        extracted = tldextract.extract(url)
        return {
            'domain': extracted.domain,
            'suffix': extracted.suffix,
            'subdomain': extracted.subdomain,
            'full_domain': f"{extracted.domain}.{extracted.suffix}",
        }
    
    def update_session_config(self):
        """Update session with adaptive configuration"""
        self.session.headers.update({
            'User-Agent': self.ua.random if hasattr(self, 'ua') else 'Mozilla/5.0 (compatible scraper)',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
        })
    
    def setup_selenium(self):
        """Setup Selenium WebDriver"""
        try:
            chrome_options = Options()
            chrome_options.add_argument('--headless')
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            chrome_options.add_argument('--disable-gpu')
            chrome_options.add_argument('--window-size=1920,1080')
            chrome_options.add_argument('--disable-blink-features=AutomationControlled')
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)
            
            if hasattr(self, 'ua'):
                chrome_options.add_argument(f'--user-agent={self.ua.random}')
            
            self.driver = webdriver.Chrome(options=chrome_options)
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            self.driver.implicitly_wait(10)
            logging.info("Selenium WebDriver initialized")
            
        except Exception as e:
            logging.warning(f"Failed to initialize Selenium: {e}")
            self.config.use_selenium = False
            self.driver = None
    
    def resume_from_previous_session(self):
        """Resume scraping from previous session"""
        if not self.config.resume_on_restart:
            return False
        
        try:
            stats = self.db.get_scraping_stats()
            if stats['completed'] > 0:
                logging.info(f"Resuming session - Previously scraped: {stats['completed']} pages")
                self.pages_scraped = stats['completed']
                return True
            return False
        except Exception as e:
            logging.error(f"Error resuming session: {e}")
            return False
    
    def scrape_website_with_enhancements(self):
        """Main scraping method with features"""
        logging.info("Starting adaptive web scraper with incremental saving...")
        logging.info(f"Target URL: {self.base_url}")
        logging.info(f"Output directory: {self.output_dir}")
        
        # Resume from previous session if enabled
        self.resume_from_previous_session()
        
        # Initialize with base URL
        self.db.add_url_to_queue(self.base_url, depth=0)
        
        consecutive_failures = 0
        max_consecutive_failures = 10
        
        while self.pages_scraped < self.config.max_pages:
            # Get next URLs to scrape
            next_urls = self.db.get_next_urls(limit=5)
            
            if not next_urls:
                logging.info("No more URLs to scrape")
                break
            
            for url, depth in next_urls:
                if self.pages_scraped >= self.config.max_pages:
                    break
                
                # Check if already scraped
                if self.db.is_url_scraped(url) == 'completed':
                    continue
                
                logging.info(f"Scraping: {url} (Page {self.pages_scraped + 1}/{self.config.max_pages})")
                
                try:
                    # Scrape the page
                    page_data = self.scrape_page(url)
                    
                    if page_data:
                        # Generate filename
                        filename_base = self.generate_filename(url, self.pages_scraped + 1)
                        
                        # Save immediately
                        file_info = self.saver.save_page_data(page_data, filename_base)
                        
                        if file_info:
                            # Update database
                            content_hash = hashlib.md5(page_data['content']['main_text'].encode()).hexdigest()
                            self.db.mark_url_completed(
                                url, 
                                file_info['json_file'],
                                content_hash,
                                page_data['content']['word_count'],
                                page_data['content'].get('language', 'unknown'),
                                page_data.get('title', '')
                            )
                            
                            # Add new URLs to queue
                            new_urls = self.extract_links_from_page_data(page_data)
                            for new_url in new_urls:
                                if self.is_valid_url(new_url) and depth < self.config.depth_limit:
                                    self.db.add_url_to_queue(new_url, discovered_from=url, depth=depth + 1)
                            
                            self.pages_scraped += 1
                            consecutive_failures = 0
                            
                            # Create backup if needed
                            if (time.time() - self.last_backup_time) > (self.config.backup_interval * 60):
                                self.saver.create_backup()
                                self.last_backup_time = time.time()
                        
                    else:
                        raise Exception("Failed to scrape page data")
                
                except Exception as e:
                    logging.error(f"Error scraping {url}: {e}")
                    self.db.mark_url_failed(url, str(e))
                    consecutive_failures += 1
                    
                    if consecutive_failures >= max_consecutive_failures:
                        logging.warning("Too many consecutive failures, taking a break...")
                        time.sleep(30)
                        consecutive_failures = 0
                
                # Progress logging
                if self.pages_scraped % 10 == 0:
                    stats = self.db.get_scraping_stats()
                    progress = self.saver.get_progress_summary()
                    elapsed = time.time() - self.start_time
                    
                    logging.info(f"Progress: {stats['completed']} completed, {stats['failed']} failed, "
                               f"{stats['queued']} queued | Files: {progress['json_files']} JSON, "
                               f"{progress['html_files']} HTML | Time: {elapsed:.1f}s")
                
                # Delay between requests
                delay = uniform(self.config.delay_min, self.config.delay_max)
                time.sleep(delay)
        
        # Final save and cleanup
        self.save_final_summary()
        logging.info(f"Scraping completed! Total pages: {self.pages_scraped}")
    
    def scrape_page(self, url):
        """Scrape a single page with error handling"""
        try:
            if self.config.use_selenium and self.driver:
                return self.scrape_with_selenium(url)
            else:
                return self.scrape_with_requests(url)
        except Exception as e:
            logging.error(f"Error scraping page {url}: {e}")
            return None
    
    def scrape_with_selenium(self, url):
        """Scrape using Selenium"""
        try:
            self.driver.get(url)
            WebDriverWait(self.driver, 15).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            
            # Get page content
            html_content = self.driver.page_source
            soup = BeautifulSoup(html_content, 'html.parser')
            
            return self.extract_page_data(soup, url, html_content)
            
        except Exception as e:
            logging.error(f"Selenium error for {url}: {e}")
            return None
    
    def scrape_with_requests(self, url):
        """Scrape using requests"""
        try:
            response = self.session.get(url, timeout=self.config.timeout)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            return self.extract_page_data(soup, response.url, response.text)
            
        except Exception as e:
            logging.error(f"Requests error for {url}: {e}")
            return None
    
    def extract_page_data(self, soup, url, html_content):
        """Extract comprehensive page data"""
        # Extract main content
        main_text = self.extract_main_content(soup)
        
        data = {
            'url': url,
            'timestamp': time.time(),
            'title': soup.title.string if soup.title else '',
            'content': {
                'main_text': main_text,
                'word_count': len(main_text.split()),
                'language': self.detect_language(main_text),
                'headings': self.extract_headings(soup),
            },
            'links': self.extract_links(soup, url),
            'html_content': html_content if self.config.save_html else None
        }
        
        return data
    
    def extract_main_content(self, soup):
        """Extract main content from page"""
        # Try common content selectors
        content_selectors = [
            'main', '.main', '.content', 'article', '.article',
            '.page-content', '.post-content', '.entry-content'
        ]
        
        for selector in content_selectors:
            content_elem = soup.select_one(selector)
            if content_elem:
                return content_elem.get_text(strip=True)
        
        # Fallback to body
        body = soup.find('body')
        if body:
            # Remove unwanted elements
            for element in body(['script', 'style', 'nav', 'header', 'footer']):
                element.decompose()
            return body.get_text(strip=True)
        
        return soup.get_text(strip=True)
    
    def extract_headings(self, soup):
        """Extract headings"""
        headings = []
        for level in range(1, 7):
            for heading in soup.find_all(f'h{level}'):
                headings.append({
                    'level': level,
                    'text': heading.get_text(strip=True)
                })
        return headings
    
    def extract_links(self, soup, base_url):
        """Extract links from page"""
        links = []
        for link in soup.find_all('a', href=True):
            href = urljoin(base_url, link['href'])
            links.append({
                'url': href,
                'text': link.get_text(strip=True)
            })
        return links
    
    def extract_links_from_page_data(self, page_data):
        """Extract URLs from page data"""
        return [link['url'] for link in page_data.get('links', [])]
    
    def detect_language(self, text):
        """Detect language of text"""
        try:
            if len(text) > 50:
                return detect(text)
        except:
            pass
        return 'en'
    
    def is_valid_url(self, url):
        """Check if URL is valid for scraping"""
        try:
            parsed = urlparse(url)
            if not parsed.netloc:
                return False
            
            # Check domain
            url_domain = tldextract.extract(url)
            base_domain = self.domain
            
            if not (url_domain.domain == base_domain['domain'] and 
                   url_domain.suffix == base_domain['suffix']):
                return False
            
            # Check patterns
            for pattern in self.config.exclude_patterns:
                if re.search(pattern, url, re.IGNORECASE):
                    return False
            
            if self.config.include_patterns:
                if not any(re.search(pattern, url, re.IGNORECASE) 
                          for pattern in self.config.include_patterns):
                    return False
            
            return True
            
        except Exception:
            return False
    
    def generate_filename(self, url, index):
        """Generate safe filename"""
        clean_url = url.replace('https://', '').replace('http://', '')
        clean_url = re.sub(r'[^\w\-_\.]', '_', clean_url)
        clean_url = clean_url.strip('_')[:50]
        
        if not clean_url:
            clean_url = f"page_{index:04d}"
        
        return clean_url
    
    def save_final_summary(self):
        """Save final scraping summary"""
        try:
            stats = self.db.get_scraping_stats()
            progress = self.saver.get_progress_summary()
            
            summary = {
                'scraping_summary': {
                    'base_url': self.base_url,
                    'total_pages': stats['completed'],
                    'failed_urls': stats['failed'],
                    'success_rate': stats['success_rate'],
                    'total_size': stats['total_size'],
                    'start_time': self.start_time,
                    'end_time': time.time(),
                    'duration': time.time() - self.start_time
                },
                'file_info': progress,
                'configuration': asdict(self.config)
            }
            
            # Save summary
            summary_path = self.output_dir / 'final_summary.json'
            with open(summary_path, 'w', encoding='utf-8') as f:
                json.dump(summary, f, ensure_ascii=False, indent=2, default=str)
            
            # Create HTML report
            self.create_html_report(summary)
            
            logging.info(f"Final summary saved: {summary_path}")
            
        except Exception as e:
            logging.error(f"Error saving final summary: {e}")
    
    def create_html_report(self, summary):
        """Create HTML report for easy viewing"""
        try:
            stats = summary['scraping_summary']
            
            html_content = f'''<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Scraping Report - {self.domain["domain"]}</title>
    <style>
        body {{ font-family: Arial, sans-serif; margin: 20px; line-height: 1.6; }}
        .header {{ background: #f4f4f4; padding: 20px; border-radius: 8px; margin-bottom: 20px; }}
        .stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin: 20px 0; }}
        .stat-card {{ background: #fff; border: 1px solid #ddd; padding: 15px; border-radius: 5px; text-align: center; }}
        .stat-number {{ font-size: 2em; font-weight: bold; color: #0066cc; }}
        .progress-bar {{ background: #f0f0f0; border-radius: 10px; overflow: hidden; height: 20px; }}
        .progress-fill {{ background: #4CAF50; height: 100%; transition: width 0.3s ease; }}
        .section {{ margin: 20px 0; padding: 15px; border-left: 4px solid #0066cc; background: #f9f9f9; }}
    </style>
</head>
<body>
    <div class="header">
        <h1>Web Scraping Report</h1>
        <p><strong>Domain:</strong> {self.domain["domain"]}</p>
        <p><strong>Base URL:</strong> <a href="{self.base_url}" target="_blank">{self.base_url}</a></p>
        <p><strong>Completed:</strong> {datetime.fromtimestamp(stats["end_time"]).strftime("%Y-%m-%d %H:%M:%S")}</p>
    </div>
    
    <div class="stats">
        <div class="stat-card">
            <div class="stat-number">{stats["total_pages"]}</div>
            <div>Pages Scraped</div>
        </div>
        <div class="stat-card">
            <div class="stat-number">{stats["success_rate"]:.1f}%</div>
            <div>Success Rate</div>
        </div>
        <div class="stat-card">
            <div class="stat-number">{stats["duration"]/3600:.1f}h</div>
            <div>Duration</div>
        </div>
        <div class="stat-card">
            <div class="stat-number">{stats["total_size"]/1024/1024:.1f}MB</div>
            <div>Data Size</div>
        </div>
    </div>
    
    <div class="section">
        <h3>Progress</h3>
        <div class="progress-bar">
            <div class="progress-fill" style="width: {stats['success_rate']:.1f}%"></div>
        </div>
        <p>Successfully scraped {stats["total_pages"]} pages with {stats["failed_urls"]} failures</p>
    </div>
    
    <div class="section">
        <h3>Output Files</h3>
        <p><strong>JSON files:</strong> <a href="json/">json/</a> directory</p>
        <p><strong>HTML files:</strong> <a href="html/">html/</a> directory</p>
        <p><strong>Database:</strong> scraping.db</p>
    </div>
    
    <div style="margin-top: 40px; padding-top: 20px; border-top: 1px solid #ddd; color: #666; font-size: 0.9em;">
        <p>Generated by Adaptive Web Scraper with incremental saving</p>
    </div>
</body>
</html>'''
            
            report_path = self.output_dir / 'report.html'
            with open(report_path, 'w', encoding='utf-8') as f:
                f.write(html_content)
            
            logging.info(f"HTML report created: {report_path}")
            
        except Exception as e:
            logging.error(f"Error creating HTML report: {e}")
    
    def cleanup(self):
        """Cleanup resources"""
        try:
            # Save final batch if any
            self.saver.save_batch_metadata()
            
            # Close Selenium driver
            if self.driver:
                self.driver.quit()
            
            # Close session
            if self.session:
                self.session.close()
                
            logging.info("Cleanup completed")
            
        except Exception as e:
            logging.error(f"Error during cleanup: {e}")
    
    def graceful_shutdown(self, signum, frame):
        """Handle graceful shutdown"""
        logging.info("Received shutdown signal, saving progress...")
        
        # Save current progress
        self.saver.save_batch_metadata()
        self.save_final_summary()
        
        # Create emergency backup
        backup_dir = self.saver.create_backup("emergency_backup")
        if backup_dir:
            logging.info(f"Emergency backup created: {backup_dir}")
        
        self.cleanup()
        
        logging.info("Graceful shutdown completed")
        sys.exit(0)

def load_config_from_file(config_path):
    """Load configuration from YAML file"""
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config_data = yaml.safe_load(f)
        
        # Handle login configuration
        login_data = config_data.pop('login_config', {})
        login_config = LoginConfig(**login_data) if login_data else LoginConfig()
        
        # Create main config
        scraping_config = ScrapingConfig(**config_data)
        scraping_config.login_config = login_config
        
        return scraping_config
    except Exception as e:
        logging.error(f"Error loading config: {e}")
        return None


class BugFixedScraper(AdaptiveWebScraper):
    """Version with critical bug fixes"""
    
    def __init__(self, config: ScrapingConfig):
        super().__init__(config)
        
        # Fix: Initialize UserAgent properly
        try:
            self.ua = UserAgent()
        except Exception:
            # Fallback if UserAgent fails
            self.ua = None
            logging.warning("UserAgent initialization failed, using fallback")
    
    def update_session_config(self):
        """Fixed session configuration"""
        user_agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        
        if self.ua:
            try:
                user_agent = self.ua.random
            except Exception:
                pass
        
        self.session.headers.update({
            'User-Agent': user_agent,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'DNT': '1',
            'Upgrade-Insecure-Requests': '1',
        })
    
    def setup_selenium(self):
        """Fixed Selenium setup with better error handling"""
        try:
            chrome_options = Options()
            chrome_options.add_argument('--headless')
            chrome_options.add_argument('--no-sandbox')
            chrome_options.add_argument('--disable-dev-shm-usage')
            chrome_options.add_argument('--disable-gpu')
            chrome_options.add_argument('--window-size=1920,1080')
            chrome_options.add_argument('--disable-blink-features=AutomationControlled')
            chrome_options.add_argument('--disable-extensions')
            chrome_options.add_argument('--disable-plugins')
            chrome_options.add_argument('--disable-images')  # Speed up by not loading images
            chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
            chrome_options.add_experimental_option('useAutomationExtension', False)
            
            # Set user agent
            user_agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            if self.ua:
                try:
                    user_agent = self.ua.random
                except Exception:
                    pass
            chrome_options.add_argument(f'--user-agent={user_agent}')
            
            # Add proxy if configured
            if hasattr(self.config, 'proxy') and self.config.proxy:
                chrome_options.add_argument(f'--proxy-server={self.config.proxy}')
            
            self.driver = webdriver.Chrome(options=chrome_options)
            
            # Execute script to hide webdriver property
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            self.driver.implicitly_wait(10)
            
            # Test driver
            self.driver.get('data:text/html,<html><body>Test</body></html>')
            
            logging.info("Selenium WebDriver initialized successfully")
            
        except Exception as e:
            logging.error(f"Failed to initialize Selenium: {e}")
            logging.info("Falling back to requests-only mode")
            self.config.use_selenium = False
            self.driver = None
    
    def scrape_with_selenium(self, url):
        """Selenium scraping with better error handling"""
        max_retries = 3
        retry_count = 0
        
        while retry_count < max_retries:
            try:
                # Navigate to page
                self.driver.get(url)
                
                # Wait for page load with multiple conditions
                WebDriverWait(self.driver, 15).until(
                    lambda driver: driver.execute_script("return document.readyState") == "complete"
                )
                
                # Additional wait for body
                WebDriverWait(self.driver, 10).until(
                    EC.presence_of_element_located((By.TAG_NAME, "body"))
                )
                
                # Handle common popups/overlays
                self.handle_popups()
                
                # Scroll to load dynamic content
                self.smart_scroll()
                
                # Get final page content
                html_content = self.driver.page_source
                
                # Validate content
                if len(html_content) < 500:
                    raise Exception("Page content too short, possible loading issue")
                
                soup = BeautifulSoup(html_content, 'html.parser')
                return self.extract_page_data(soup, url, html_content)
                
            except TimeoutException:
                retry_count += 1
                logging.warning(f"Timeout loading {url}, retry {retry_count}/{max_retries}")
                if retry_count < max_retries:
                    time.sleep(5 * retry_count)  # Progressive delay
                continue
                
            except Exception as e:
                retry_count += 1
                logging.error(f"Selenium error for {url} (attempt {retry_count}): {e}")
                if retry_count < max_retries:
                    time.sleep(2 * retry_count)
                    
                    # Try to refresh driver on certain errors
                    if "chrome not reachable" in str(e).lower():
                        try:
                            self.driver.quit()
                        except:
                            pass
                        self.setup_selenium()
                        if not self.driver:
                            return None
                continue
        
        logging.error(f"Failed to scrape {url} after {max_retries} attempts")
        return None
    
    def handle_popups(self):
        """popup handling"""
        popup_selectors = [
            # Cookie banners
            '.cookie-banner button',
            '.cookie-consent button',
            '.gdpr-accept',
            '.privacy-accept',
            '[aria-label*="accept"]',
            '[aria-label*="Accept"]',
            
            # General popups
            '.popup-close',
            '.modal-close',
            '.overlay-close',
            '.close-button',
            '[aria-label*="close"]',
            '[aria-label*="Close"]',
            
            # Common close buttons
            'button[class*="close"]',
            'span[class*="close"]',
            '.dismiss',
            '[data-dismiss]'
        ]
        
        for selector in popup_selectors:
            try:
                elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                for element in elements:
                    if element.is_displayed() and element.is_enabled():
                        # Try JavaScript click first (more reliable)
                        try:
                            self.driver.execute_script("arguments[0].click();", element)
                            time.sleep(1)
                            break
                        except:
                            # Fallback to regular click
                            try:
                                element.click()
                                time.sleep(1)
                                break
                            except:
                                continue
            except Exception as e:
                logging.debug(f"Error handling popup with selector {selector}: {e}")
                continue
    
    def smart_scroll(self):
        """scrolling with better performance"""
        try:
            # Get initial height
            last_height = self.driver.execute_script("return document.body.scrollHeight")
            scroll_attempts = 0
            max_scrolls = min(self.config.scroll_attempts, 10)
            
            while scroll_attempts < max_scrolls:
                # Scroll down gradually
                scroll_height = last_height // 3  # Scroll 1/3 of the page at a time
                for i in range(3):
                    self.driver.execute_script(f"window.scrollTo(0, {scroll_height * (i + 1)});")
                    time.sleep(0.5)
                
                # Wait for content to load
                time.sleep(2)
                
                # Check if new content loaded
                new_height = self.driver.execute_script("return document.body.scrollHeight")
                if new_height == last_height:
                    # No new content, try loading any "load more" buttons
                    self.click_load_more_buttons()
                    
                    # Check again
                    final_height = self.driver.execute_script("return document.body.scrollHeight")
                    if final_height == last_height:
                        break
                    new_height = final_height
                
                last_height = new_height
                scroll_attempts += 1
            
            # Scroll back to top for consistent behavior
            self.driver.execute_script("window.scrollTo(0, 0);")
            time.sleep(1)
            
        except Exception as e:
            logging.debug(f"Error during scrolling: {e}")
    
    def click_load_more_buttons(self):
        """Click load more buttons if present"""
        load_more_selectors = [
            'button[class*="load-more"]',
            'button[class*="show-more"]',
            'a[class*="load-more"]',
            'a[class*="show-more"]',
            '[data-action*="load"]',
            '.load-more',
            '.show-more'
        ]
        
        for selector in load_more_selectors:
            try:
                elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                for element in elements:
                    if element.is_displayed() and element.is_enabled():
                        self.driver.execute_script("arguments[0].click();", element)
                        time.sleep(2)
                        return  # Only click one button
            except:
                continue
    
    def detect_language(self, text):
        """Fixed language detection with fallbacks"""
        if not text or len(text.strip()) < 20:
            return 'en'
        
        try:
            # Clean text for better detection
            import re
            clean_text = re.sub(r'[^\w\s]', ' ', text)
            clean_text = ' '.join(clean_text.split()[:1000])  # Use first 1000 words max
            
            if len(clean_text) > 50:
                detected = detect(clean_text)
                return detected if detected else 'en'
        except Exception as e:
            logging.debug(f"Language detection failed: {e}")
        
        # Fallback to configured language or English
        return getattr(self.config, 'prioritize_language', 'en') or 'en'

def main():
    """main function with better error handling"""
    print("Web Scraper with Incremental Saving")
    print("=" * 60)
    
    # Load configuration
    config_file = 'config.yaml'
    if not os.path.exists(config_file):
        print(f"Configuration file '{config_file}' not found!")
        print("Please create a config.yaml file or run the configuration wizard.")
        return
    
    config = load_config_from_file(config_file)
    if not config:
        print("Failed to load configuration")
        return
    
    print(f"Target URL: {config.base_url}")
    print(f"Max pages: {config.max_pages}")
    print(f"Save frequency: every {config.save_frequency} pages")
    print(f"Output format: {config.output_format}")
    print(f"Use Selenium: {config.use_selenium}")
    print(f"Resume on restart: {config.resume_on_restart}")
    print("=" * 60)
    
    # Create scraper with bug fixes
    scraper = BugFixedScraper(config)
    
    try:
        # Start scraping
        scraper.scrape_website_with_enhancements()
        print("\nScraping completed successfully!")
        
    except KeyboardInterrupt:
        logging.info("Scraping interrupted by user")
        print("\nScraping interrupted by user")
        
    except Exception as e:
        logging.error(f"Scraping failed: {e}")
        print(f"\nScraping failed: {e}")
        
    finally:
        # Always cleanup
        scraper.cleanup()
        
        # Show final stats
        try:
            stats = scraper.db.get_scraping_stats()
            print(f"\nFinal Statistics:")
            print(f"Pages completed: {stats['completed']}")
            print(f"Pages failed: {stats['failed']}")
            print(f"Success rate: {stats['success_rate']:.1f}%")
            print(f"Output directory: {scraper.output_dir}")
        except:
            pass

if __name__ == "__main__":
    main()