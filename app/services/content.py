# app/services/content.py
import logging
from typing import Dict 
from app.core.processor.content_processor import ContentProcessor

logger = logging.getLogger(__name__)

class ContentService:
    def __init__(self):
        self.processor = ContentProcessor()
    
    def process_content(self, input_dir: str, output_dir: str, action: str) -> Dict:
        """Process content with the specified action"""
        if action == "convert":
            result = self.processor.convert_to_markdown(input_dir, output_dir)
            return {"converted_files": result}
        elif action == "vector-db":
            result = self.processor.build_vector_database(input_dir)
            return {"vector_chunks": result}
        elif action == "pipeline":
            return self.processor.process_content_pipeline(input_dir, output_dir)
        else:
            raise ValueError(f"Unknown action: {action}")
    
    def search_content(self, query: str, db_path: str, n_results: int, detailed: bool) -> Dict:
        """Search content in vector database"""
        return self.processor.search_database(query, db_path, n_results, detailed)
    
    def get_database_stats(self, db_path: str) -> Dict:
        """Get database statistics"""
        return self.processor.get_database_stats(db_path)