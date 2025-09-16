# quick_config.py
import yaml
import sys
from pathlib import Path

def generate_quick_config(url, website_type="auto", max_pages=100, use_login=False):
    """Generate a quick configuration for common use cases"""
    
    base_config = {
        'base_url': url,
        'max_pages': max_pages,
        'delay_min': 1.0,
        'delay_max': 3.0,
        'timeout': 30,
        'use_selenium': True,
        'save_html': True,
        'prioritize_language': None,
        'max_workers': 3,
        'depth_limit': 10,
        'download_media': False,
        'follow_redirects': True,
        'respect_robots': True,
        'proxy': None,
        'user_agent_rotation': True,
        'handle_cookies': True,
        'javascript_timeout': 15,
        'scroll_attempts': 10,
        'output_format': 'json',
        'compress_output': False,
        'save_screenshots': False,
        'custom_selectors': {},
        'website_specific': {}
    }
    
    # Website-specific configurations
    configs = {
        'documentation': {
            'include_patterns': [r'.*\.html$', r'.*docs.*', r'.*reference.*', r'.*guide.*'],
            'exclude_patterns': [r'.*\.pdf$', r'.*/search\?.*', r'.*/edit.*', r'.*/download.*'],
            'scroll_attempts': 3,
            'delay_min': 0.5,
            'delay_max': 2.0
        },
        'ecommerce': {
            'include_patterns': [r'.*/product/.*', r'.*/category/.*', r'.*/shop/.*', r'.*/item/.*'],
            'exclude_patterns': [r'.*/cart.*', r'.*/checkout.*', r'.*/account.*', r'.*/login.*', r'.*/review.*'],
            'delay_min': 2.0,
            'delay_max': 5.0,
            'respect_robots': True
        },
        'blog': {
            'include_patterns': [r'.*/post/.*', r'.*/article/.*', r'.*/blog/.*', r'.*\d{4}/\d{2}/.*'],
            'exclude_patterns': [r'.*/tag/.*', r'.*/author/.*', r'.*/category/.*', r'.*/search.*', r'.*/page/\d+'],
            'delay_min': 1.0,
            'delay_max': 3.0
        },
        'news': {
            'include_patterns': [r'.*/article/.*', r'.*/story/.*', r'.*/news/.*', r'.*\d{4}/\d{2}/\d{2}/.*'],
            'exclude_patterns': [r'.*/sports/.*', r'.*/weather/.*', r'.*/breaking-news.*'],
            'delay_min': 1.5,
            'delay_max': 4.0
        },
        'forum': {
            'include_patterns': [r'.*/topic/.*', r'.*/thread/.*', r'.*/discussion/.*', r'.*/post/.*'],
            'exclude_patterns': [r'.*/user/.*', r'.*/profile/.*', r'.*/private.*', r'.*/admin.*'],
            'delay_min': 2.0,
            'delay_max': 4.0
        },
        'wiki': {
            'include_patterns': [r'.*/wiki/.*', r'.*/page/.*'],
            'exclude_patterns': [r'.*/edit.*', r'.*/history.*', r'.*/talk.*', r'.*/special:.*'],
            'delay_min': 1.0,
            'delay_max': 2.5
        }
    }
    
    # Apply website-specific config
    if website_type in configs:
        base_config.update(configs[website_type])
    else:
        # General configuration
        base_config.update({
            'include_patterns': [r'.*\.html$', r'.*\.htm$', r'.*\.php$'],
            'exclude_patterns': [
                r'.*\.(pdf|doc|docx|zip|exe|js|css|jpg|png|gif|svg)$',
                r'.*/search\?.*', r'.*/login.*', r'.*/register.*'
            ]
        })
    
    # Login configuration
    base_config['login_config'] = {
        'enabled': use_login,
        'login_url': '',
        'username': '',
        'password': '',
        'username_field': 'username',
        'password_field': 'password',
        'submit_button': 'submit',
        'login_check_url': None,
        'success_indicators': ['dashboard', 'profile', 'logout', 'welcome'],
        'failure_indicators': ['error', 'invalid', 'incorrect', 'failed'],
        'two_factor_enabled': False,
        'captcha_handling': False,
        'session_duration': 3600,
        'save_session': True,
        'pre_login_actions': [],
        'post_login_actions': []
    }
    
    return base_config

def main():
    if len(sys.argv) < 2:
        print("Usage: python quick_config.py <URL> [website_type] [max_pages] [use_login]")
        print("\nWebsite types: documentation, ecommerce, blog, news, forum, wiki, general")
        print("Examples:")
        print("  python quick_config.py https://docs.python.org documentation 500")
        print("  python quick_config.py https://stackoverflow.com forum 200")
        print("  python quick_config.py https://example.com general 100")
        return
    
    url = sys.argv[1]
    website_type = sys.argv[2] if len(sys.argv) > 2 else "auto"
    max_pages = int(sys.argv[3]) if len(sys.argv) > 3 else 100
    use_login = sys.argv[4].lower() == 'true' if len(sys.argv) > 4 else False
    
    config = generate_quick_config(url, website_type, max_pages, use_login)
    
    # Save configuration
    config_file = 'config.yaml'
    with open(config_file, 'w', encoding='utf-8') as f:
        yaml.dump(config, f, default_flow_style=False, allow_unicode=True)
    
    print(f"✅ Configuration generated: {config_file}")
    print(f"   URL: {url}")
    print(f"   Type: {website_type}")
    print(f"   Max pages: {max_pages}")
    print(f"   Login required: {use_login}")
    print("\nYou can now run: python scraper.py")

if __name__ == "__main__":
    main()