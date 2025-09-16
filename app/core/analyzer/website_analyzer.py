# app/core/analyzer/website_analyze.py

#!/usr/bin/env python3
"""
Website Analyzer
Analyze a website's structure to suggest optimal scraping configuration
"""

import requests
from bs4 import BeautifulSoup
import re
import sys
from urllib.parse import urljoin, urlparse
import yaml
from collections import Counter
import logging

logging.basicConfig(level=logging.INFO)

class WebsiteAnalyzer:
    def __init__(self, url):
        self.base_url = url
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        
    def analyze(self):
        """Perform comprehensive website analysis"""
        print(f"🔍 Analyzing website: {self.base_url}")
        print("=" * 60)
        
        try:
            response = self.session.get(self.base_url, timeout=10)
            soup = BeautifulSoup(response.text, 'html.parser')
            
            analysis = {
                'basic_info': self._analyze_basic_info(soup, response),
                'content_structure': self._analyze_content_structure(soup),
                'navigation': self._analyze_navigation(soup),
                'forms': self._analyze_forms(soup),
                'javascript': self._analyze_javascript_requirements(soup),
                'url_patterns': self._analyze_url_patterns(soup),
                'language_support': self._analyze_language_support(soup),
                'suggested_config': {}
            }
            
            # Generate configuration suggestions
            analysis['suggested_config'] = self._generate_config_suggestions(analysis)
            
            self._print_analysis_report(analysis)
            return analysis
            
        except Exception as e:
            print(f"❌ Analysis failed: {e}")
            return None
    
    def _analyze_basic_info(self, soup, response):
        """Analyze basic website information"""
        info = {
            'title': soup.title.string if soup.title else 'No title',
            'status_code': response.status_code,
            'content_type': response.headers.get('content-type', 'Unknown'),
            'server': response.headers.get('server', 'Unknown'),
            'page_size': len(response.text),
            'has_robots_txt': self._check_robots_txt()
        }
        
        # Check for common CMS/frameworks
        info['technology'] = self._detect_technology(soup, response)
        
        return info
    
    def _analyze_content_structure(self, soup):
        """Analyze content structure and selectors"""
        structure = {
            'main_content_selectors': [],
            'navigation_selectors': [],
            'pagination_selectors': [],
            'heading_structure': {},
            'content_density': 0
        }
        
        # Find potential main content areas
        main_candidates = [
            'main', '.main', '.content', '.main-content', 
            'article', '.article', '.post', '.entry-content',
            '#content', '#main', '.page-content', '.body-content'
        ]
        
        for selector in main_candidates:
            elements = soup.select(selector)
            if elements:
                text_length = sum(len(elem.get_text()) for elem in elements)
                if text_length > 100:  # Minimum content threshold
                    structure['main_content_selectors'].append({
                        'selector': selector,
                        'count': len(elements),
                        'avg_content_length': text_length // len(elements)
                    })
        
        # Analyze heading structure
        for level in range(1, 7):
            headings = soup.find_all(f'h{level}')
            if headings:
                structure['heading_structure'][f'h{level}'] = {
                    'count': len(headings),
                    'examples': [h.get_text()[:50] for h in headings[:3]]
                }
        
        # Calculate content density (text vs HTML ratio)
        total_text = len(soup.get_text())
        total_html = len(str(soup))
        structure['content_density'] = total_text / total_html if total_html > 0 else 0
        
        return structure
    
    def _analyze_navigation(self, soup):
        """Analyze navigation structure"""
        nav_info = {
            'nav_elements': [],
            'menu_items': [],
            'breadcrumbs': [],
            'pagination': []
        }
        
        # Find navigation elements
        nav_selectors = ['nav', '.nav', '.navigation', '.menu', '.navbar', '.header-menu']
        for selector in nav_selectors:
            elements = soup.select(selector)
            for elem in elements:
                links = elem.find_all('a', href=True)
                if links:
                    nav_info['nav_elements'].append({
                        'selector': selector,
                        'link_count': len(links),
                        'sample_links': [link.get('href') for link in links[:5]]
                    })
        
        # Find breadcrumb navigation
        breadcrumb_selectors = ['.breadcrumb', '.breadcrumbs', '.crumb', '.path']
        for selector in breadcrumb_selectors:
            elements = soup.select(selector)
            if elements:
                nav_info['breadcrumbs'].append(selector)
        
        # Find pagination
        pagination_selectors = ['.pagination', '.pager', '.page-nav', '.next', '.prev']
        for selector in pagination_selectors:
            elements = soup.select(selector)
            if elements:
                nav_info['pagination'].append(selector)
        
        return nav_info
    
    def _analyze_forms(self, soup):
        """Analyze forms and login requirements"""
        forms_info = {
            'total_forms': 0,
            'login_forms': [],
            'search_forms': [],
            'other_forms': []
        }
        
        forms = soup.find_all('form')
        forms_info['total_forms'] = len(forms)
        
        for form in forms:
            form_data = {
                'action': form.get('action', ''),
                'method': form.get('method', 'get').lower(),
                'inputs': []
            }
            
            # Analyze form inputs
            inputs = form.find_all(['input', 'textarea', 'select'])
            for inp in inputs:
                input_type = inp.get('type', 'text')
                input_name = inp.get('name', '')
                form_data['inputs'].append({
                    'type': input_type,
                    'name': input_name
                })
            
            # Categorize form
            form_text = form.get_text().lower()
            input_names = [inp.get('name', '').lower() for inp in inputs]
            
            if any(keyword in form_text or keyword in str(input_names) for keyword in ['login', 'signin', 'password', 'username', 'email']):
                forms_info['login_forms'].append(form_data)
            elif any(keyword in form_text or keyword in str(input_names) for keyword in ['search', 'query', 'q']):
                forms_info['search_forms'].append(form_data)
            else:
                forms_info['other_forms'].append(form_data)
        
        return forms_info
    
    def _analyze_javascript_requirements(self, soup):
        """Analyze JavaScript requirements"""
        js_info = {
            'script_count': 0,
            'external_scripts': [],
            'inline_scripts': 0,
            'frameworks_detected': [],
            'dynamic_content_likely': False
        }
        
        scripts = soup.find_all('script')
        js_info['script_count'] = len(scripts)
        
        for script in scripts:
            src = script.get('src')
            if src:
                js_info['external_scripts'].append(src)
                
                # Detect common frameworks
                if 'react' in src.lower():
                    js_info['frameworks_detected'].append('React')
                elif 'vue' in src.lower():
                    js_info['frameworks_detected'].append('Vue')
                elif 'angular' in src.lower():
                    js_info['frameworks_detected'].append('Angular')
                elif 'jquery' in src.lower():
                    js_info['frameworks_detected'].append('jQuery')
            else:
                js_info['inline_scripts'] += 1
        
        # Check for dynamic content indicators
        dynamic_indicators = [
            'data-*', 'ng-*', 'v-*', 'react', 'vue', 'spa',
            'ajax', 'fetch', 'xhr', 'dynamic', 'load-more'
        ]
        
        page_text = str(soup).lower()
        js_info['dynamic_content_likely'] = any(indicator in page_text for indicator in dynamic_indicators)
        
        return js_info
    
    def _analyze_url_patterns(self, soup):
        """Analyze URL patterns from links"""
        patterns = {
            'total_links': 0,
            'internal_links': 0,
            'external_links': 0,
            'url_patterns': [],
            'file_extensions': []
        }
        
        links = soup.find_all('a', href=True)
        patterns['total_links'] = len(links)
        
        internal_urls = []
        external_count = 0
        extensions = []
        
        for link in links:
            href = link.get('href')
            if not href:
                continue
                
            # Make absolute URL
            absolute_url = urljoin(self.base_url, href)
            parsed_base = urlparse(self.base_url)
            parsed_url = urlparse(absolute_url)
            
            if parsed_url.netloc == parsed_base.netloc:
                internal_urls.append(absolute_url)
                patterns['internal_links'] += 1
                
                # Extract file extension
                path = parsed_url.path.lower()
                if '.' in path.split('/')[-1]:
                    ext = path.split('.')[-1]
                    if ext:
                        extensions.append(ext)
            else:
                external_count += 1
        
        patterns['external_links'] = external_count
        patterns['file_extensions'] = list(Counter(extensions).most_common(10))
        
        # Analyze URL patterns
        path_patterns = []
        for url in internal_urls[:50]:  # Sample first 50 URLs
            parsed = urlparse(url)
            path = parsed.path.strip('/')
            if path:
                path_patterns.append(path)
        
        # Find common path patterns
        common_patterns = []
        for pattern in set(path_patterns):
            if len([p for p in path_patterns if pattern in p]) > 2:
                common_patterns.append(pattern)
        
        patterns['url_patterns'] = common_patterns[:10]
        
        return patterns
    
    def _analyze_language_support(self, soup):
        """Analyze language support"""
        lang_info = {
            'page_language': '',
            'language_switchers': [],
            'multilingual': False
        }
        
        # Get page language
        html_tag = soup.find('html')
        if html_tag:
            lang_info['page_language'] = html_tag.get('lang', 'Unknown')
        
        # Find language switchers
        lang_links = soup.find_all('a', href=True)
        lang_patterns = []
        
        for link in lang_links:
            href = link.get('href', '')
            text = link.get_text().strip()
            
            # Check for language codes in URL
            if re.search(r'/[a-z]{2}/', href) or re.search(r'lang=\w{2}', href):
                lang_patterns.append({'url': href, 'text': text})
            
            # Check for language names
            if len(text) == 2 and text.isalpha():
                lang_patterns.append({'url': href, 'text': text})
        
        lang_info['language_switchers'] = lang_patterns[:5]
        lang_info['multilingual'] = len(lang_patterns) > 0
        
        return lang_info
    
    def _detect_technology(self, soup, response):
        """Detect website technology/CMS"""
        technologies = []
        
        # Check headers
        server = response.headers.get('server', '').lower()
        if 'wordpress' in server:
            technologies.append('WordPress')
        elif 'drupal' in server:
            technologies.append('Drupal')
        
        # Check HTML content
        html_content = str(soup).lower()
        
        tech_indicators = {
            'WordPress': ['wp-content', 'wp-includes', 'wordpress'],
            'Drupal': ['drupal', '/sites/default/', 'drupal.js'],
            'Django': ['csrfmiddlewaretoken', 'django'],
            'React': ['react', '_react'],
            'Vue.js': ['vue.js', 'vue.min.js'],
            'Angular': ['angular', 'ng-'],
            'Bootstrap': ['bootstrap', 'btn btn-'],
            'Sphinx': ['_static', 'sphinx', 'readthedocs'],
            'GitBook': ['gitbook', 'gitiles'],
            'MediaWiki': ['mediawiki', 'mw-'],
            'Shopify': ['shopify', 'shop.js'],
            'Magento': ['magento', 'mage/'],
            'WooCommerce': ['woocommerce', 'wc-']
        }
        
        for tech, indicators in tech_indicators.items():
            if any(indicator in html_content for indicator in indicators):
                technologies.append(tech)
        
        return technologies
    
    def _check_robots_txt(self):
        """Check if robots.txt exists"""
        try:
            robots_url = urljoin(self.base_url, '/robots.txt')
            response = self.session.head(robots_url, timeout=5)
            return response.status_code == 200
        except:
            return False
    
    def _generate_config_suggestions(self, analysis):
        """Generate scraping configuration suggestions"""
        config = {
            'use_selenium': False,
            'delay_min': 1.0,
            'delay_max': 3.0,
            'max_pages': 100,
            'include_patterns': [],
            'exclude_patterns': [],
            'login_required': False,
            'website_type': 'general'
        }
        
        # Determine if Selenium is needed
        js_info = analysis['javascript']
        if (js_info['script_count'] > 10 or 
            js_info['frameworks_detected'] or 
            js_info['dynamic_content_likely']):
            config['use_selenium'] = True
            config['javascript_timeout'] = 15
        
        # Suggest delays based on complexity
        if js_info['script_count'] > 20:
            config['delay_min'] = 2.0
            config['delay_max'] = 5.0
        
        # Detect website type and patterns
        technologies = analysis['basic_info']['technology']
        url_patterns = analysis['url_patterns']['url_patterns']
        
        if any(tech in ['Sphinx', 'GitBook', 'readthedocs'] for tech in technologies):
            config['website_type'] = 'documentation'
            config['include_patterns'] = [r'.*\.html', r'.*docs.*']
            config['exclude_patterns'] = [r'.*\.pdf', r'.*/search\?.*']
        elif any(tech in ['Shopify', 'WooCommerce', 'Magento'] for tech in technologies):
            config['website_type'] = 'ecommerce'
            config['include_patterns'] = [r'.*/product/.*', r'.*/category/.*']
            config['exclude_patterns'] = [r'.*/cart.*', r'.*/checkout.*']
        elif any(tech in ['WordPress', 'Drupal'] for tech in technologies):
            config['website_type'] = 'blog'
            config['include_patterns'] = [r'.*/post/.*', r'.*/article/.*']
        elif 'MediaWiki' in technologies:
            config['website_type'] = 'wiki'
            config['include_patterns'] = [r'.*/wiki/.*']
            config['exclude_patterns'] = [r'.*/edit.*', r'.*/talk.*']
        
        # Check for login requirements
        if analysis['forms']['login_forms']:
            config['login_required'] = True
        
        # Estimate reasonable max_pages based on site size
        link_count = analysis['url_patterns']['internal_links']
        if link_count > 1000:
            config['max_pages'] = 500
        elif link_count > 100:
            config['max_pages'] = 200
        else:
            config['max_pages'] = 50
        
        return config
    
    def _print_analysis_report(self, analysis):
        """Print formatted analysis report"""
        print("\n📊 WEBSITE ANALYSIS REPORT")
        print("=" * 60)
        
        # Basic info
        basic = analysis['basic_info']
        print(f"Title: {basic['title']}")
        print(f"Technology: {', '.join(basic['technology']) if basic['technology'] else 'Unknown'}")
        print(f"Page size: {basic['page_size']:,} bytes")
        print(f"Has robots.txt: {'Yes' if basic['has_robots_txt'] else 'No'}")
        
        # Content structure
        structure = analysis['content_structure']
        print(f"\n📄 CONTENT STRUCTURE")
        print(f"Content density: {structure['content_density']:.2%}")
        print(f"Main content selectors found: {len(structure['main_content_selectors'])}")
        
        if structure['heading_structure']:
            print("Heading structure:")
            for level, info in structure['heading_structure'].items():
                print(f"  {level}: {info['count']} headings")
        
        # JavaScript requirements
        js = analysis['javascript']
        print(f"\n⚡ JAVASCRIPT ANALYSIS")
        print(f"Total scripts: {js['script_count']}")
        print(f"Frameworks: {', '.join(js['frameworks_detected']) if js['frameworks_detected'] else 'None detected'}")
        print(f"Dynamic content likely: {'Yes' if js['dynamic_content_likely'] else 'No'}")
        
        # URL patterns
        urls = analysis['url_patterns']
        print(f"\n🔗 URL ANALYSIS")
        print(f"Total links: {urls['total_links']}")
        print(f"Internal links: {urls['internal_links']}")
        print(f"External links: {urls['external_links']}")
        
        if urls['file_extensions']:
            print(f"Common file types: {', '.join([f'{ext}({count})' for ext, count in urls['file_extensions'][:5]])}")
        
        # Forms
        forms = analysis['forms']
        print(f"\n📝 FORMS ANALYSIS")
        print(f"Total forms: {forms['total_forms']}")
        print(f"Login forms: {len(forms['login_forms'])}")
        print(f"Search forms: {len(forms['search_forms'])}")
        
        # Language support
        lang = analysis['language_support']
        print(f"\n🌐 LANGUAGE SUPPORT")
        print(f"Page language: {lang['page_language']}")
        print(f"Multilingual: {'Yes' if lang['multilingual'] else 'No'}")
        
        # Configuration suggestions
        config = analysis['suggested_config']
        print(f"\n⚙️ CONFIGURATION SUGGESTIONS")
        print(f"Website type: {config['website_type']}")
        print(f"Use Selenium: {'Yes' if config['use_selenium'] else 'No'}")
        print(f"Login required: {'Yes' if config['login_required'] else 'No'}")
        print(f"Suggested max pages: {config['max_pages']}")
        print(f"Suggested delays: {config['delay_min']}-{config['delay_max']}s")
        
        print(f"\n✅ Analysis complete! Use these insights to configure your scraper.")
    
    def save_analysis(self, analysis, filename='website_analysis.yaml'):
        """Save analysis results to file"""
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                yaml.dump(analysis, f, default_flow_style=False, allow_unicode=True)
            print(f"📁 Analysis saved to {filename}")
        except Exception as e:
            print(f"❌ Failed to save analysis: {e}")

def main():
    if len(sys.argv) < 2:
        print("Usage: python analyze_website.py <URL>")
        print("Example: python analyze_website.py https://docs.python.org")
        return
    
    url = sys.argv[1]
    analyzer = WebsiteAnalyzer(url)
    analysis = analyzer.analyze()
    
    if analysis:
        # Ask if user wants to save analysis
        save_choice = input("\nSave analysis to file? (y/n): ").lower()
        if save_choice == 'y':
            analyzer.save_analysis(analysis)
        
        # Ask if user wants to generate config
        config_choice = input("Generate scraper configuration? (y/n): ").lower()
        if config_choice == 'y':
            suggested_config = analysis['suggested_config']
            
            # Enhance config with full structure
            full_config = {
                'base_url': url,
                'max_pages': suggested_config['max_pages'],
                'delay_min': suggested_config['delay_min'],
                'delay_max': suggested_config['delay_max'],
                'use_selenium': suggested_config['use_selenium'],
                'website_type': suggested_config['website_type'],
                'include_patterns': suggested_config['include_patterns'],
                'exclude_patterns': suggested_config['exclude_patterns'],
                'timeout': 30,
                'save_html': True,
                'login_config': {
                    'enabled': suggested_config['login_required']
                }
            }
            
            with open('config.yaml', 'w', encoding='utf-8') as f:
                yaml.dump(full_config, f, default_flow_style=False, allow_unicode=True)
            
            print("✅ Configuration saved to config.yaml")
            print("You can now run: python scraper.py")

if __name__ == "__main__":
    main()
