# app/utils/helpers.py
import uuid
import os
import re
from pathlib import Path

def generate_task_id() -> str:
    """Generate a unique task ID"""
    return str(uuid.uuid4())

def format_file_size(size_bytes: int) -> str:
    """Format file size in human-readable format"""
    if size_bytes == 0:
        return "0B"
    
    size_names = ["B", "KB", "MB", "GB"]
    i = 0
    while size_bytes >= 1024 and i < len(size_names) - 1:
        size_bytes /= 1024.0
        i += 1
        
    return f"{size_bytes:.2f}{size_names[i]}"

def safe_filename(filename: str) -> str:
    """Convert a string to a safe filename"""
    # Replace invalid characters with underscores
    safe_name = re.sub(r'[\\/*?:"<>|]', "_", filename)
    # Limit length to avoid filesystem issues
    return safe_name[:100]