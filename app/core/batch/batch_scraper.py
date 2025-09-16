# app/core/batch/batch_scraper.py

#!/usr/bin/env python3
"""
Batch Scraper
Scrape multiple websites with different configurations
"""

import yaml
import json
import os
import time
from pathlib import Path
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
import argparse

class BatchScraper:
    def __init__(self, batch_config_file):
        self.batch_config = self.load_batch_config(batch_config_file)
        self.results = []
        
    def load_batch_config(self, config_file):
        """Load batch configuration file"""
        with open(config_file, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    
    def run_batch_scraping(self):
        """Run batch scraping for multiple websites"""
        websites = self.batch_config.get('websites', [])
        max_concurrent = self.batch_config.get('max_concurrent', 3)
        
        print(f"🚀 Starting batch scraping for {len(websites)} websites")
        print(f"Max concurrent: {max_concurrent}")
        print("=" * 60)
        
        with ThreadPoolExecutor(max_workers=max_concurrent) as executor:
            future_to_website = {
                executor.submit(self.scrape_single_website, website): website 
                for website in websites
            }
            
            for future in as_completed(future_to_website):
                website = future_to_website[future]
                try:
                    result = future.result()
                    self.results.append(result)
                    print(f"✅ Completed: {website['name']}")
                except Exception as e:
                    print(f"❌ Failed: {website['name']} - {str(e)}")
                    self.results.append({
                        'website': website['name'],
                        'status': 'failed',
                        'error': str(e)
                    })
        
        self.save_batch_results()
        print(f"\n🎉 Batch scraping completed! Results saved.")
    
    def scrape_single_website(self, website_config):
        """Scrape a single website"""
        # Import your scraper here to avoid circular imports
        from app.core.scraper import BugFixedScraper, ScrapingConfig, LoginConfig
        
        # Create configuration
        login_config = LoginConfig(**website_config.get('login_config', {}))
        scraping_config = ScrapingConfig(
            **{k: v for k, v in website_config.items() if k != 'login_config'}
        )
        scraping_config.login_config = login_config
        
        # Run scraper
        scraper = BugFixedScraper(scraping_config)
        
        start_time = time.time()
        try:
            scraper.scrape_website_with_enhancements()
            end_time = time.time()
            
            return {
                'website': website_config.get('name', website_config['base_url']),
                'url': website_config['base_url'],
                'status': 'completed',
                'pages_scraped': len(scraper.scraped_data),
                'failed_urls': len(scraper.failed_urls),
                'duration': end_time - start_time,
                'output_directory': f"scraped_content/{scraper.domain['domain']}"
            }
        except Exception as e:
            return {
                'website': website_config.get('name', website_config['base_url']),
                'status': 'failed',
                'error': str(e),
                'duration': time.time() - start_time
            }
        finally:
            scraper.cleanup()
    
    def save_batch_results(self):
        """Save batch scraping results"""
        timestamp = int(time.time())
        results_file = f'batch_results_{timestamp}.json'
        
        batch_summary = {
            'timestamp': timestamp,
            'total_websites': len(self.batch_config.get('websites', [])),
            'successful': len([r for r in self.results if r['status'] == 'completed']),
            'failed': len([r for r in self.results if r['status'] == 'failed']),
            'total_pages_scraped': sum(r.get('pages_scraped', 0) for r in self.results),
            'results': self.results
        }
        
        with open(results_file, 'w', encoding='utf-8') as f:
            json.dump(batch_summary, f, indent=2, ensure_ascii=False)
        
        print(f"📊 Batch results saved to: {results_file}")

def create_sample_batch_config():
    """Create a sample batch configuration file"""
    sample_config = {
        'max_concurrent': 2,
        'websites': [
            {
                'name': 'Python Documentation',
                'base_url': 'https://docs.python.org/3/',
                'max_pages': 100,
                'website_type': 'documentation',
                'use_selenium': False,
                'delay_min': 1.0,
                'delay_max': 2.0,
                'login_config': {'enabled': False}
            },
            {
                'name': 'Example Blog',
                'base_url': 'https://example-blog.com',
                'max_pages': 50,
                'website_type': 'blog',
                'use_selenium': True,
                'delay_min': 2.0,
                'delay_max': 4.0,
                'login_config': {'enabled': False}
            }
        ]
    }
    
    with open('batch_config.yaml', 'w', encoding='utf-8') as f:
        yaml.dump(sample_config, f, default_flow_style=False, allow_unicode=True)
    
    print("✅ Sample batch configuration created: batch_config.yaml")

def main():
    parser = argparse.ArgumentParser(description='Batch web scraper')
    parser.add_argument('--config', default='batch_config.yaml', help='Batch configuration file')
    parser.add_argument('--create-sample', action='store_true', help='Create sample configuration')
    
    args = parser.parse_args()
    
    if args.create_sample:
        create_sample_batch_config()
        return
    
    if not os.path.exists(args.config):
        print(f"❌ Configuration file not found: {args.config}")
        print("Create one with: python batch_scraper.py --create-sample")
        return
    
    batch_scraper = BatchScraper(args.config)
    batch_scraper.run_batch_scraping()

if __name__ == "__main__":
    main()