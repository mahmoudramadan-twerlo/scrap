# setup.py
from setuptools import setup, find_packages

setup(
    name="fastapi-web-scraper",
    version="1.0.0",
    description="A comprehensive web scraping API with content processing capabilities",
    author="Your Name",
    author_email="your.email@example.com",
    packages=find_packages(),
    install_requires=[
        "fastapi>=0.68.0",
        "uvicorn>=0.15.0",
        "pydantic>=1.8.0",
        "requests>=2.25.0",
        "beautifulsoup4>=4.9.0",
        "selenium>=4.0.0",
        "html2text>=2020.1.16",
        "chromadb>=0.3.0",
        "sentence-transformers>=2.2.0",
        "tiktoken>=0.3.0",
        "python-multipart>=0.0.5",
        "aiofiles>=0.7.0",
        "Jinja2>=3.0.0",
        "python-dotenv>=0.19.0",
        "fake-useragent>=1.2.0",
        "langdetect>=1.0.9",
        "PyYAML>=6.0.0",
    ],
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
    ],
    python_requires=">=3.8",
)