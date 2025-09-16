# app/core/scraper/database.py
import sqlite3
import json
import logging
import hashlib
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any, Tuple
from pathlib import Path
from contextlib import contextmanager
from dataclasses import dataclass
import threading
from concurrent.futures import ThreadPoolExecutor
import time
import queue

logger = logging.getLogger(__name__)

@dataclass
class DatabaseConfig:
    """Configuration for database operations"""
    db_path: str
    connection_timeout: int = 30
    max_connections: int = 10
    auto_vacuum: bool = True
    journal_mode: str = "WAL"  # Write-Ahead Logging for better concurrency
    synchronous: str = "NORMAL"  # Balance between safety and performance
    cache_size: int = -2000  # 2MB cache

class ConnectionPool:
    def __init__(self, db_path, max_connections=10):
        self.db_path = db_path
        self.max_connections = max_connections
        self.pool = queue.Queue(maxsize=max_connections)
        self.lock = threading.Lock()
        
        # Pre-populate pool
        for _ in range(max_connections):
            conn = self._create_connection()
            self.pool.put(conn)
    
    def _create_connection(self):
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn
    
    @contextmanager
    def get_connection(self):
        conn = None
        try:
            conn = self.pool.get(timeout=30)
            yield conn
        finally:
            if conn:
                self.pool.put(conn)
                
class DatabaseManager:
    """Thread-safe database manager for scraping operations"""
    
    def __init__(self, config: DatabaseConfig):
        self.config = config
        self.db_path = Path(config.db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Thread-local storage for connections
        self._local = threading.local()
        self._lock = threading.Lock()
        
        # Initialize database
        self._initialize_database()
        
        logger.info(f"Database manager initialized: {self.db_path}")
    
    @contextmanager
    def get_connection(self):
        """Get thread-safe database connection"""
        if not hasattr(self._local, 'connection') or self._local.connection is None:
            self._local.connection = self._create_connection()
        
            connection = self._local.connection
            try:
                yield connection
                # yield self._local.connection
            except Exception as e:
                # Rollback on error
                try:
                    connection.rollback()
                except Exception:
                    # Connection might be broken, create a new one
                    try:
                        connection.close()
                    except:
                        pass
                    self._local.connection = None
                raise e
        else:
            # Commit on success
            try:
                connection.commit()
            except Exception as e:
                try:
                    connection.rollback()
                except:
                    pass
                self._local.connection = None
                raise e
    
    def _create_connection(self) -> sqlite3.Connection:
        """Create and configure database connection"""
        conn = sqlite3.connect(
            self.db_path,
            timeout=self.config.connection_timeout,
            check_same_thread=False
        )
        
        # Configure connection
        conn.execute(f"PRAGMA journal_mode={self.config.journal_mode}")
        conn.execute(f"PRAGMA synchronous={self.config.synchronous}")
        conn.execute(f"PRAGMA cache_size={self.config.cache_size}")
        
        if self.config.auto_vacuum:
            conn.execute("PRAGMA auto_vacuum=INCREMENTAL")
        
        # Enable foreign keys
        conn.execute("PRAGMA foreign_keys=ON")
        
        # Set row factory for dict-like access
        conn.row_factory = sqlite3.Row
        
        return conn
    
    def _initialize_database(self):
        """Initialize database with required tables"""
        with self.get_connection() as conn:
            cursor = conn.cursor()
            
            # URLs table - tracks all discovered and processed URLs
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS urls (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT UNIQUE NOT NULL,
                    url_hash TEXT UNIQUE NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    priority INTEGER DEFAULT 0,
                    depth INTEGER DEFAULT 0,
                    discovered_from TEXT,
                    first_seen DATETIME DEFAULT CURRENT_TIMESTAMP,
                    last_updated DATETIME DEFAULT CURRENT_TIMESTAMP,
                    retry_count INTEGER DEFAULT 0,
                    max_retries INTEGER DEFAULT 3,
                    next_retry_after DATETIME,
                    
                    -- Processing results
                    processing_time REAL,
                    response_code INTEGER,
                    response_size INTEGER,
                    content_type TEXT,
                    content_hash TEXT,
                    language TEXT,
                    
                    -- Error tracking
                    last_error TEXT,
                    error_count INTEGER DEFAULT 0,
                    
                    -- Metadata
                    metadata TEXT,  -- JSON
                    
                    UNIQUE(url_hash)
                )
            ''')
            
            # Content table - stores processed content
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS content (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url_id INTEGER NOT NULL,
                    content_hash TEXT UNIQUE NOT NULL,
                    title TEXT,
                    main_text TEXT,
                    word_count INTEGER,
                    language TEXT,
                    extracted_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    
                    -- Content metadata
                    headings TEXT,  -- JSON
                    links TEXT,     -- JSON
                    images TEXT,    -- JSON
                    metadata TEXT,  -- JSON
                    
                    -- File paths
                    html_file_path TEXT,
                    json_file_path TEXT,
                    
                    FOREIGN KEY (url_id) REFERENCES urls (id) ON DELETE CASCADE
                )
            ''')
            
            # Links table - tracks extracted links
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS extracted_links (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_url_id INTEGER NOT NULL,
                    target_url TEXT NOT NULL,
                    target_url_hash TEXT NOT NULL,
                    link_text TEXT,
                    link_title TEXT,
                    link_type TEXT DEFAULT 'internal',
                    extracted_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    
                    FOREIGN KEY (source_url_id) REFERENCES urls (id) ON DELETE CASCADE
                )
            ''')
            
            # Sessions table - tracks scraping sessions
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS scraping_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT UNIQUE NOT NULL,
                    base_url TEXT NOT NULL,
                    started_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    ended_at DATETIME,
                    status TEXT DEFAULT 'active',
                    pages_processed INTEGER DEFAULT 0,
                    pages_failed INTEGER DEFAULT 0,
                    total_size INTEGER DEFAULT 0,
                    configuration TEXT,  -- JSON
                    
                    -- Performance metrics
                    average_processing_time REAL,
                    total_processing_time REAL
                )
            ''')
            
            # Performance metrics table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS performance_metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url_id INTEGER NOT NULL,
                    metric_name TEXT NOT NULL,
                    metric_value REAL NOT NULL,
                    measured_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    
                    FOREIGN KEY (url_id) REFERENCES urls (id) ON DELETE CASCADE
                )
            ''')
            
            # Create indexes for better performance
            indexes = [
                "CREATE INDEX IF NOT EXISTS idx_urls_status ON urls(status)",
                "CREATE INDEX IF NOT EXISTS idx_urls_priority ON urls(priority DESC)",
                "CREATE INDEX IF NOT EXISTS idx_urls_hash ON urls(url_hash)",
                "CREATE INDEX IF NOT EXISTS idx_urls_depth ON urls(depth)",
                "CREATE INDEX IF NOT EXISTS idx_urls_last_updated ON urls(last_updated)",
                "CREATE INDEX IF NOT EXISTS idx_content_hash ON content(content_hash)",
                "CREATE INDEX IF NOT EXISTS idx_content_url_id ON content(url_id)",
                "CREATE INDEX IF NOT EXISTS idx_links_source ON extracted_links(source_url_id)",
                "CREATE INDEX IF NOT EXISTS idx_links_target_hash ON extracted_links(target_url_hash)",
                "CREATE INDEX IF NOT EXISTS idx_sessions_id ON scraping_sessions(session_id)",
                "CREATE INDEX IF NOT EXISTS idx_metrics_url_id ON performance_metrics(url_id)"
            ]
            
            for index_sql in indexes:
                cursor.execute(index_sql)
            
            conn.commit()
            logger.info("Database tables and indexes created successfully")

class ScrapingRepository:
    """Repository for scraping-related database operations"""
    
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
    
    def add_url(self, url: str, priority: int = 0, depth: int = 0, 
                discovered_from: str = None, metadata: Dict = None) -> Optional[int]:
        """Add URL to the processing queue"""
        try:
            url_hash = hashlib.sha256(url.encode()).hexdigest()
            metadata_json = json.dumps(metadata) if metadata else None
            
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR IGNORE INTO urls 
                    (url, url_hash, priority, depth, discovered_from, metadata)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (url, url_hash, priority, depth, discovered_from, metadata_json))
                
                if cursor.rowcount > 0:
                    url_id = cursor.lastrowid
                    conn.commit()
                    logger.debug(f"Added URL to queue: {url}")
                    return url_id
                else:
                    # URL already exists, get its ID
                    cursor.execute("SELECT id FROM urls WHERE url_hash = ?", (url_hash,))
                    result = cursor.fetchone()
                    return result['id'] if result else None
                    
        except Exception as e:
            logger.error(f"Error adding URL {url}: {e}")
            return None
    
    def get_next_urls(self, limit: int = 10, status: str = 'pending') -> List[Dict]:
        """Get next URLs to process"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                # Get URLs that are ready for processing
                cursor.execute('''
                    SELECT id, url, priority, depth, retry_count, discovered_from
                    FROM urls 
                    WHERE status = ? 
                    AND (next_retry_after IS NULL OR next_retry_after <= CURRENT_TIMESTAMP)
                    AND retry_count < max_retries
                    ORDER BY priority DESC, first_seen ASC
                    LIMIT ?
                ''', (status, limit))

                # cursor.execute('''
                #     SELECT url, depth FROM url_queue 
                #     WHERE url NOT IN (SELECT url FROM scraped_urls WHERE status IN ('completed', 'failed'))
                #     ORDER BY priority DESC, id ASC 
                #     LIMIT ?
                # ''', (limit,))
                
                return [dict(row) for row in cursor.fetchall()]
                
        except Exception as e:
            logger.error(f"Error getting next URLs: {e}")
            return []
    
    def mark_url_processing(self, url_id: int) -> bool:
        """Mark URL as currently being processed"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    UPDATE urls 
                    SET status = 'processing', last_updated = CURRENT_TIMESTAMP
                    WHERE id = ? AND status = 'pending'
                ''', (url_id,))
                
                success = cursor.rowcount > 0
                if success:
                    conn.commit()
                return success
                
        except Exception as e:
            logger.error(f"Error marking URL {url_id} as processing: {e}")
            return False
    
    def mark_url_completed(self, url_id: int, processing_time: float, 
                          response_code: int, response_size: int,
                          content_type: str = None, language: str = None) -> bool:
        """Mark URL as successfully processed"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    UPDATE urls 
                    SET status = 'completed', 
                        last_updated = CURRENT_TIMESTAMP,
                        processing_time = ?,
                        response_code = ?,
                        response_size = ?,
                        content_type = ?,
                        language = ?
                    WHERE id = ?
                ''', (processing_time, response_code, response_size, 
                      content_type, language, url_id))
                
                success = cursor.rowcount > 0
                if success:
                    conn.commit()
                    logger.debug(f"Marked URL {url_id} as completed")
                return success
                
        except Exception as e:
            logger.error(f"Error marking URL {url_id} as completed: {e}")
            return False
    
    def mark_url_failed(self, url_id: int, error_message: str, 
                       retry_after_minutes: int = 60) -> bool:
        """Mark URL as failed and optionally schedule retry"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                # Get current retry count
                cursor.execute("SELECT retry_count, max_retries FROM urls WHERE id = ?", (url_id,))
                result = cursor.fetchone()
                
                if not result:
                    return False
                
                retry_count = result['retry_count'] + 1
                max_retries = result['max_retries']
                
                if retry_count >= max_retries:
                    # Final failure
                    status = 'failed'
                    next_retry = None
                else:
                    # Schedule retry
                    status = 'pending'
                    retry_delay = timedelta(minutes=retry_after_minutes * retry_count)
                    next_retry = datetime.now() + retry_delay
                
                cursor.execute('''
                    UPDATE urls 
                    SET status = ?, 
                        last_updated = CURRENT_TIMESTAMP,
                        retry_count = ?,
                        last_error = ?,
                        error_count = error_count + 1,
                        next_retry_after = ?
                    WHERE id = ?
                ''', (status, retry_count, error_message, next_retry, url_id))
                
                success = cursor.rowcount > 0
                if success:
                    conn.commit()
                    logger.debug(f"Marked URL {url_id} as {status} (retry {retry_count})")
                return success
                
        except Exception as e:
            logger.error(f"Error marking URL {url_id} as failed: {e}")
            return False
    
    def save_content(self, url_id: int, content_data: Dict, 
                    html_file_path: str = None, json_file_path: str = None) -> Optional[int]:
        """Save extracted content"""
        try:
            content_hash = hashlib.sha256(
                content_data.get('main_text', '').encode()
            ).hexdigest()
            
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                # Check for duplicate content
                cursor.execute(
                    "SELECT id FROM content WHERE content_hash = ?", 
                    (content_hash,)
                )
                if cursor.fetchone():
                    logger.debug(f"Duplicate content detected for URL {url_id}")
                    return None
                
                cursor.execute('''
                    INSERT INTO content 
                    (url_id, content_hash, title, main_text, word_count, 
                     language, headings, links, images, metadata,
                     html_file_path, json_file_path)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    url_id,
                    content_hash,
                    content_data.get('title', ''),
                    content_data.get('main_text', ''),
                    content_data.get('word_count', 0),
                    content_data.get('language', 'en'),
                    json.dumps(content_data.get('headings', [])),
                    json.dumps(content_data.get('links', [])),
                    json.dumps(content_data.get('images', [])),
                    json.dumps(content_data.get('metadata', {})),
                    html_file_path,
                    json_file_path
                ))
                
                content_id = cursor.lastrowid
                
                # Update URL with content hash
                cursor.execute(
                    "UPDATE urls SET content_hash = ? WHERE id = ?",
                    (content_hash, url_id)
                )
                
                conn.commit()
                logger.debug(f"Saved content for URL {url_id}")
                return content_id
                
        except Exception as e:
            logger.error(f"Error saving content for URL {url_id}: {e}")
            return None
    
    def save_extracted_links(self, source_url_id: int, links: List[Dict]) -> int:
        """Save extracted links"""
        saved_count = 0
        
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                for link in links:
                    target_url = link.get('url', '')
                    if not target_url:
                        continue
                    
                    target_url_hash = hashlib.sha256(target_url.encode()).hexdigest()
                    
                    cursor.execute('''
                        INSERT OR IGNORE INTO extracted_links
                        (source_url_id, target_url, target_url_hash, 
                         link_text, link_title, link_type)
                        VALUES (?, ?, ?, ?, ?, ?)
                    ''', (
                        source_url_id,
                        target_url,
                        target_url_hash,
                        link.get('text', ''),
                        link.get('title', ''),
                        link.get('type', 'internal')
                    ))
                    
                    if cursor.rowcount > 0:
                        saved_count += 1
                
                conn.commit()
                logger.debug(f"Saved {saved_count} links for URL {source_url_id}")
                
        except Exception as e:
             logger.error(f"Error saving links for URL {source_url_id}: {e}")
        
        return saved_count
    
    def get_scraping_stats(self, session_id: str = None) -> Dict[str, Any]:
        """Get comprehensive scraping statistics"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                stats = {}
                
                # Basic counts
                cursor.execute("SELECT COUNT(*) FROM urls WHERE status = 'completed'")
                stats['completed'] = cursor.fetchone()[0]
                
                cursor.execute("SELECT COUNT(*) FROM urls WHERE status = 'failed'")
                stats['failed'] = cursor.fetchone()[0]
                
                cursor.execute("SELECT COUNT(*) FROM urls WHERE status = 'pending'")
                stats['pending'] = cursor.fetchone()[0]
                
                cursor.execute("SELECT COUNT(*) FROM urls WHERE status = 'processing'")
                stats['processing'] = cursor.fetchone()[0]
                
                # Content stats
                cursor.execute("SELECT COUNT(*) FROM content")
                stats['content_items'] = cursor.fetchone()[0]
                
                cursor.execute("SELECT SUM(response_size) FROM urls WHERE status = 'completed'")
                total_size = cursor.fetchone()[0]
                stats['total_size'] = total_size if total_size else 0
                
                cursor.execute("SELECT SUM(word_count) FROM content")
                total_words = cursor.fetchone()[0]
                stats['total_words'] = total_words if total_words else 0
                
                # Performance stats
                cursor.execute('''
                    SELECT AVG(processing_time), MIN(processing_time), MAX(processing_time)
                    FROM urls WHERE status = 'completed' AND processing_time IS NOT NULL
                ''')
                perf_result = cursor.fetchone()
                if perf_result and perf_result[0]:
                    stats['avg_processing_time'] = perf_result[0]
                    stats['min_processing_time'] = perf_result[1]
                    stats['max_processing_time'] = perf_result[2]
                else:
                    stats['avg_processing_time'] = 0
                    stats['min_processing_time'] = 0
                    stats['max_processing_time'] = 0
                
                # Success rate
                total_processed = stats['completed'] + stats['failed']
                stats['success_rate'] = (stats['completed'] / total_processed * 100) if total_processed > 0 else 0
                
                # Language distribution
                cursor.execute('''
                    SELECT language, COUNT(*) as count
                    FROM content
                    WHERE language IS NOT NULL
                    GROUP BY language
                    ORDER BY count DESC
                    LIMIT 10
                ''')
                stats['language_distribution'] = dict(cursor.fetchall())
                
                # Recent activity (last 24 hours)
                cursor.execute('''
                    SELECT COUNT(*) FROM urls 
                    WHERE last_updated > datetime('now', '-24 hours')
                ''')
                stats['recent_activity'] = cursor.fetchone()[0]
                
                return stats
                
        except Exception as e:
            logger.error(f"Error getting scraping stats: {e}")
            return {}
    
    def cleanup_old_data(self, days_old: int = 30) -> int:
        """Clean up old failed URLs and orphaned data"""
        cleaned_count = 0
        
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                # Clean old failed URLs
                cursor.execute('''
                    DELETE FROM urls 
                    WHERE status = 'failed' 
                    AND last_updated < datetime('now', '-{} days')
                '''.format(days_old))
                
                cleaned_count += cursor.rowcount
                
                # Clean orphaned extracted_links
                cursor.execute('''
                    DELETE FROM extracted_links 
                    WHERE source_url_id NOT IN (SELECT id FROM urls)
                ''')
                
                cleaned_count += cursor.rowcount
                
                # Clean orphaned content
                cursor.execute('''
                    DELETE FROM content 
                    WHERE url_id NOT IN (SELECT id FROM urls)
                ''')
                
                cleaned_count += cursor.rowcount
                
                conn.commit()
                logger.info(f"Cleaned up {cleaned_count} old database records")
                
        except Exception as e:
            logger.error(f"Error cleaning up database: {e}")
        
        return cleaned_count
    
    def is_url_processed(self, url: str) -> Optional[str]:
        """Check if URL has been processed"""
        try:
            url_hash = hashlib.sha256(url.encode()).hexdigest()
            
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT status FROM urls WHERE url_hash = ?", 
                    (url_hash,)
                )
                result = cursor.fetchone()
                return result['status'] if result else None
                
        except Exception as e:
            logger.error(f"Error checking URL status: {e}")
            return None
    
    def get_url_info(self, url: str) -> Optional[Dict]:
        """Get detailed information about a URL"""
        try:
            url_hash = hashlib.sha256(url.encode()).hexdigest()
            
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT u.*, c.title, c.word_count, c.language as content_language
                    FROM urls u
                    LEFT JOIN content c ON u.id = c.url_id
                    WHERE u.url_hash = ?
                ''', (url_hash,))
                
                result = cursor.fetchone()
                return dict(result) if result else None
                
        except Exception as e:
            logger.error(f"Error getting URL info: {e}")
            return None

class SessionManager:
    """Manages scraping sessions"""
    
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
    
    def start_session(self, session_id: str, base_url: str, 
                     configuration: Dict = None) -> bool:
        """Start a new scraping session"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                config_json = json.dumps(configuration) if configuration else None
                
                cursor.execute('''
                    INSERT INTO scraping_sessions 
                    (session_id, base_url, configuration)
                    VALUES (?, ?, ?)
                ''', (session_id, base_url, config_json))
                
                conn.commit()
                logger.info(f"Started scraping session: {session_id}")
                return True
                
        except Exception as e:
            logger.error(f"Error starting session {session_id}: {e}")
            return False
    
    def update_session_stats(self, session_id: str, pages_processed: int = None, 
                           pages_failed: int = None, total_size: int = None) -> bool:
        """Update session statistics"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                updates = []
                params = []
                
                if pages_processed is not None:
                    updates.append("pages_processed = ?")
                    params.append(pages_processed)
                
                if pages_failed is not None:
                    updates.append("pages_failed = ?")
                    params.append(pages_failed)
                
                if total_size is not None:
                    updates.append("total_size = ?")
                    params.append(total_size)
                
                if updates:
                    params.append(session_id)
                    cursor.execute(f'''
                        UPDATE scraping_sessions 
                        SET {', '.join(updates)}
                        WHERE session_id = ?
                    ''', params)
                    
                    conn.commit()
                    return cursor.rowcount > 0
                
        except Exception as e:
            logger.error(f"Error updating session stats: {e}")
            return False
    
    def end_session(self, session_id: str, status: str = 'completed') -> bool:
        """End a scraping session"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                cursor.execute('''
                    UPDATE scraping_sessions 
                    SET ended_at = CURRENT_TIMESTAMP, status = ?
                    WHERE session_id = ?
                ''', (status, session_id))
                
                success = cursor.rowcount > 0
                if success:
                    conn.commit()
                    logger.info(f"Ended scraping session: {session_id}")
                
                return success
                
        except Exception as e:
            logger.error(f"Error ending session {session_id}: {e}")
            return False
    
    def get_active_sessions(self) -> List[Dict]:
        """Get list of active sessions"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT * FROM scraping_sessions 
                    WHERE status = 'active'
                    ORDER BY started_at DESC
                ''')
                
                return [dict(row) for row in cursor.fetchall()]
                
        except Exception as e:
            logger.error(f"Error getting active sessions: {e}")
            return []

class PerformanceTracker:
    """Tracks performance metrics for optimization"""
    
    def __init__(self, db_manager: DatabaseManager):
        self.db = db_manager
    
    def record_metric(self, url_id: int, metric_name: str, value: float):
        """Record a performance metric"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO performance_metrics 
                    (url_id, metric_name, metric_value)
                    VALUES (?, ?, ?)
                ''', (url_id, metric_name, value))
                
                conn.commit()
                
        except Exception as e:
            logger.debug(f"Error recording metric {metric_name}: {e}")
    
    def get_performance_summary(self, hours: int = 24) -> Dict[str, Any]:
        """Get performance summary for recent data"""
        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()
                
                cursor.execute('''
                    SELECT 
                        metric_name,
                        COUNT(*) as count,
                        AVG(metric_value) as avg_value,
                        MIN(metric_value) as min_value,
                        MAX(metric_value) as max_value,
                        STDEV(metric_value) as std_dev
                    FROM performance_metrics
                    WHERE measured_at > datetime('now', '-{} hours')
                    GROUP BY metric_name
                '''.format(hours))
                
                metrics = {}
                for row in cursor.fetchall():
                    metrics[row['metric_name']] = {
                        'count': row['count'],
                        'average': row['avg_value'],
                        'minimum': row['min_value'],
                        'maximum': row['max_value'],
                        'std_deviation': row['std_dev'] if row['std_dev'] else 0
                    }
                
                return metrics
                
        except Exception as e:
            logger.error(f"Error getting performance summary: {e}")
            return {}

# Utility functions
def create_database_manager(db_path: str, **kwargs) -> DatabaseManager:
    """Factory function to create database manager"""
    config = DatabaseConfig(db_path=db_path, **kwargs)
    return DatabaseManager(config)

def migrate_database(db_path: str) -> bool:
    """Run database migrations"""
    try:
        # This would contain actual migration logic
        # For now, just recreate tables
        config = DatabaseConfig(db_path=db_path)
        manager = DatabaseManager(config)
        logger.info(f"Database migration completed: {db_path}")
        return True
        
    except Exception as e:
        logger.error(f"Database migration failed: {e}")
        return False