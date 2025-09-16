# app/utils/validators.py
import re
from urllib.parse import urlparse
from pathlib import Path

def validate_url_security(url: str) -> bool:
    """Enhanced URL validation with security checks"""
    try:
        parsed = urlparse(url)
        
        # Basic validation
        if not all([parsed.scheme, parsed.netloc]):
            return False
        
        # Security checks
        if parsed.scheme not in ['http', 'https']:
            return False
        
        # Prevent internal network access
        hostname = parsed.hostname
        if hostname:
            import ipaddress
            try:
                ip = ipaddress.ip_address(hostname)
                if ip.is_private or ip.is_loopback:
                    return False
            except ValueError:
                pass  # Not an IP address
        
        return True
    except:
        return False

def validate_url(url: str) -> bool:
    """Validate URL format"""
    try:
        result = urlparse(url)
        return all([result.scheme, result.netloc])
    except:
        return False

def sanitize_directory_name(name: str) -> str:
    """Sanitize directory names to prevent path traversal"""
    # Remove path separators and dangerous characters
    safe_name = re.sub(r'[<>:"/\\|?*]', '_', name)
    safe_name = re.sub(r'\.\.', '_', safe_name)  # Remove ..
    return safe_name[:100]  # Limit length

def validate_directory(path: str) -> bool:
    """Validate directory path"""
    try:
        path_obj = Path(path)
        return path_obj.exists() and path_obj.is_dir()
    except:
        return False