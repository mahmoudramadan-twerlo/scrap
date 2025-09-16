# app/core/processor/html_converter.py
import json
import os
import re
import logging
from typing import List, Dict
from pathlib import Path
import yaml
from bs4 import BeautifulSoup
import html2text
from dataclasses import dataclass

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

@dataclass
class ConversionConfig:
    """Configuration for HTML/JSON to Markdown conversion"""
    input_directory: str
    output_directory: str = "markdown_output"
    convert_html: bool = True
    convert_json: bool = True
    include_metadata: bool = True
    include_links: bool = True
    include_images: bool = True
    include_code_blocks: bool = True
    max_heading_level: int = 6
    preserve_formatting: bool = True
    clean_whitespace: bool = True
    add_frontmatter: bool = True

class HTMLJSONConverter:
    """Converts HTML and JSON files to clean Markdown"""
    
    def __init__(self, config: ConversionConfig):
        self.config = config
        self.h2t = html2text.HTML2Text()
        self.setup_html2text()
        
    def setup_html2text(self):
        """Configure html2text converter"""
        self.h2t.ignore_links = not self.config.include_links
        self.h2t.ignore_images = not self.config.include_images
        self.h2t.body_width = 0  # Don't wrap lines
        self.h2t.protect_links = True
        self.h2t.wrap_links = False
        self.h2t.unicode_snob = True
        self.h2t.escape_snob = True
    
    def convert_html_file(self, html_path: str) -> str:
        """Convert HTML file to Markdown"""
        try:
            with open(html_path, 'r', encoding='utf-8') as f:
                html_content = f.read()
            
            # Parse with BeautifulSoup for cleaning
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # Remove unwanted elements
            for element in soup(['script', 'style', 'nav', 'header', 'footer', 'aside']):
                element.decompose()
            
            # Convert to markdown
            markdown = self.h2t.handle(str(soup))
            
            # Clean up the markdown
            markdown = self.clean_markdown(markdown)
            
            return markdown
            
        except Exception as e:
            logging.error(f"Error converting HTML file {html_path}: {e}")
            return ""
    
    def convert_json_file(self, json_path: str) -> str:
        """Convert JSON file to Markdown"""
        try:
            with open(json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            markdown_parts = []
            
            # Add frontmatter if enabled
            if self.config.add_frontmatter:
                frontmatter = self.create_frontmatter(data)
                markdown_parts.append(frontmatter)
            
            # Add title
            title = data.get('title', 'Untitled')
            if title:
                markdown_parts.append(f"# {title}")
                markdown_parts.append("")
            
            # Add URL and metadata
            if self.config.include_metadata:
                url = data.get('url', '')
                if url:
                    markdown_parts.append(f"**Source URL:** {url}")
                    markdown_parts.append("")
                
                # Add metadata
                metadata = data.get('metadata', {})
                if metadata.get('description'):
                    markdown_parts.append(f"**Description:** {metadata['description']}")
                    markdown_parts.append("")
            
            # Add main content
            content = data.get('content', {})
            main_text = content.get('main_text', '')
            if main_text:
                # Convert HTML in main text to markdown if needed
                if '<' in main_text and '>' in main_text:
                    main_text = self.h2t.handle(main_text)
                markdown_parts.append(main_text)
                markdown_parts.append("")
            
            # Add headings structure
            if self.config.include_metadata and content.get('headings'):
                markdown_parts.append("## Page Structure")
                markdown_parts.append("")
                for heading in content['headings']:
                    level = min(heading['level'], self.config.max_heading_level)
                    prefix = "#" * (level + 1)  # +1 because we used # for title
                    markdown_parts.append(f"{prefix} {heading['text']}")
                markdown_parts.append("")
            
            # Add code blocks
            if self.config.include_code_blocks and content.get('code_blocks'):
                markdown_parts.append("## Code Examples")
                markdown_parts.append("")
                for i, code_block in enumerate(content['code_blocks']):
                    if code_block['type'] == 'pre_code':
                        lang = code_block.get('language', '').replace('language-', '') or 'text'
                        markdown_parts.append(f"```{lang}")
                        markdown_parts.append(code_block['content'])
                        markdown_parts.append("```")
                        markdown_parts.append("")
                    elif code_block['type'] == 'inline_code':
                        markdown_parts.append(f"Inline code: `{code_block['content']}`")
                        markdown_parts.append("")
            
            # Add images
            if self.config.include_images and content.get('images'):
                markdown_parts.append("## Images")
                markdown_parts.append("")
                for img in content['images']:
                    alt_text = img.get('alt', 'Image')
                    src = img.get('src', '')
                    title = img.get('title', '')
                    if title:
                        markdown_parts.append(f"![{alt_text}]({src} \"{title}\")")
                    else:
                        markdown_parts.append(f"![{alt_text}]({src})")
                markdown_parts.append("")
            
            # Add links
            if self.config.include_links and data.get('links'):
                markdown_parts.append("## Related Links")
                markdown_parts.append("")
                for link in data['links'][:10]:  # Limit to first 10 links
                    text = link.get('text', '').strip()
                    url = link.get('url', '')
                    if text and url and text != url:
                        markdown_parts.append(f"- [{text}]({url})")
                markdown_parts.append("")
            
            # Join all parts
            markdown = "\n".join(markdown_parts)
            
            # Clean up
            if self.config.clean_whitespace:
                markdown = self.clean_markdown(markdown)
            
            return markdown
            
        except Exception as e:
            logging.error(f"Error converting JSON file {json_path}: {e}")
            return ""
    
    def create_frontmatter(self, data: Dict) -> str:
        """Create YAML frontmatter for the markdown file"""
        metadata = data.get('metadata', {})
        content = data.get('content', {})
        
        frontmatter = {
            'title': data.get('title', 'Untitled'),
            'url': data.get('url', ''),
            'scraped_at': data.get('timestamp', ''),
            'word_count': content.get('word_count', 0),
            'language': content.get('language', 'en')
        }
        
        # Add metadata fields if they exist
        if metadata.get('description'):
            frontmatter['description'] = metadata['description']
        if metadata.get('keywords'):
            frontmatter['keywords'] = metadata['keywords']
        if metadata.get('author'):
            frontmatter['author'] = metadata['author']
        
        # Convert to YAML
        yaml_str = yaml.dump(frontmatter, default_flow_style=False, allow_unicode=True)
        return f"---\n{yaml_str}---\n"
    
    def clean_markdown(self, markdown: str) -> str:
        """Clean up markdown formatting"""
        if not self.config.clean_whitespace:
            return markdown
        
        # Remove excessive whitespace
        markdown = re.sub(r'\n\s*\n\s*\n', '\n\n', markdown)
        
        # Clean up list formatting
        markdown = re.sub(r'\n\s*\*\s*\n', '\n', markdown)
        
        # Fix heading spacing
        markdown = re.sub(r'\n#+\s*\n', '\n', markdown)
        
        # Remove trailing whitespace
        lines = [line.rstrip() for line in markdown.split('\n')]
        markdown = '\n'.join(lines)
        
        return markdown.strip()
    
    def convert_directory(self):
        """Convert all HTML and JSON files in the input directory"""
        input_path = Path(self.config.input_directory)
        output_path = Path(self.config.output_directory)
        output_path.mkdir(exist_ok=True)
        
        converted_count = 0
        
        # Convert JSON files
        if self.config.convert_json:
            json_dir = input_path / "json"
            if json_dir.exists():
                for json_file in json_dir.glob("*.json"):
                    if json_file.name == "scraping_summary.json":
                        continue  # Skip summary file
                    
                    logging.info(f"Converting JSON: {json_file.name}")
                    markdown = self.convert_json_file(str(json_file))
                    
                    if markdown:
                        output_file = output_path / f"{json_file.stem}.md"
                        with open(output_file, 'w', encoding='utf-8') as f:
                            f.write(markdown)
                        converted_count += 1
        
        # Convert HTML files
        if self.config.convert_html:
            html_dir = input_path / "html"
            if html_dir.exists():
                for html_file in html_dir.glob("*.html"):
                    if html_file.name == "index.html":
                        continue  # Skip index file
                    
                    logging.info(f"Converting HTML: {html_file.name}")
                    markdown = self.convert_html_file(str(html_file))
                    
                    if markdown:
                        output_file = output_path / f"{html_file.stem}_html.md"
                        with open(output_file, 'w', encoding='utf-8') as f:
                            f.write(markdown)
                        converted_count += 1
        
        logging.info(f"Conversion completed! {converted_count} files converted to markdown")
        return converted_count


def main():
    """Example usage of the HTML/JSON converter"""
    config = ConversionConfig(
        input_directory="scraped_content/example_com",
        output_directory="markdown_output",
        convert_html=True,
        convert_json=True,
        include_metadata=True,
        add_frontmatter=True
    )
    
    converter = HTMLJSONConverter(config)
    converted_count = converter.convert_directory()
    print(f"Converted {converted_count} files to markdown")


if __name__ == "__main__":
    main()