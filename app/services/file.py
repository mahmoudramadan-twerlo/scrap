# app/services/file.py
import logging
import shutil
from pathlib import Path
from typing import List, Dict, Optional

logger = logging.getLogger(__name__)

class FileService:
    def __init__(self):
        self.scraped_dir = Path("scraped_content")
    
    def list_scraped_directories(self) -> List[Dict]:
        """List all scraped content directories"""
        if not self.scraped_dir.exists():
            return []
        
        directories = []
        for item in self.scraped_dir.iterdir():
            if item.is_dir():
                json_count = len(list((item / "json").glob("*.json"))) if (item / "json").exists() else 0
                html_count = len(list((item / "html").glob("*.html"))) if (item / "html").exists() else 0
                
                directories.append({
                    "name": item.name,
                    "path": str(item),
                    "json_files": json_count,
                    "html_files": html_count,
                    "has_report": (item / "report.html").exists(),
                    "has_database": (item / "scraping.db").exists()
                })
        
        return directories
    
    def get_scraping_report(self, directory: str) -> Optional[str]:
        """Get HTML report for a scraping job"""
        report_path = self.scraped_dir / directory / "report.html"
        
        if not report_path.exists():
            return None
        
        try:
            with open(report_path, 'r', encoding='utf-8') as f:
                return f.read()
        except Exception as e:
            logger.error(f"Error reading report: {e}")
            return None
    
    def create_zip_archive(self, source_dir: Path, zip_path: str) -> bool:
        """Create a ZIP archive of a directory"""
        try:
            shutil.make_archive(zip_path[:-4], 'zip', source_dir)
            return True
        except Exception as e:
            logger.error(f"Error creating ZIP archive: {e}")
            return False