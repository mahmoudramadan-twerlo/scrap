# FastAPI Web Scraper

A modern **FastAPI-based web scraping and analysis platform**.  
This project provides scraping via `requests` and `selenium`, processes scraped content into structured formats, and supports further analysis with vector databases and custom processors.

---

## 🚀 Features

- **FastAPI REST API** with modular routes
- **Multiple scrapers**:
  - `RequestsScraper` for lightweight scraping
  - `SeleniumScraper` for stealth/dynamic content
- **Content processing**:
  - HTML → Markdown
  - Text cleaning and validation
  - Vector database integration
- **Analysis tools** for websites
- **File management endpoints** (upload/download)
- **Batch scraping support**
- **Dockerized** for easy deployment
- Organized, extensible codebase

---

## 📂 Project Structure

```

fastapi-web-scraper/
├── app/
│   ├── __init__.py
│   ├── main.py                 # FastAPI app initialization
│   ├── config.py              # Configuration management
│   └── api/
│       ├── __init__.py
│       ├── routes/
│       │   ├── __init__.py
│       │   ├── scraping.py    # Scraping endpoints
│       │   ├── content.py     # Content processing endpoints
│       │   ├── analysis.py    # Website analysis endpoints
│       │   └── files.py       # File management endpoints
│       ├── dependencies.py    # Dependency injection
│       └── middleware.py      # Custom middleware
│   ├── core/
│   │   ├── __init__.py
│   │   ├── scraper/
│   │   │   ├── __init__.py
│   │   │   ├── base.py        # Base scraper class
│   │   │   ├── selenium_scraper.py
│   │   │   ├── requests_scraper.py
│   │   │   └── database.py    # Scraping database
│   │   ├── processor/
│   │   │   ├── __init__.py
│   │   │   ├── html_converter.py
│   │   │   ├── vector_db.py
│   │   │   └── content_processor.py
│   │   ├── analyzer/
│   │   │   ├── __init__.py
│   │   │   └── website_analyzer.py
│   │   └── batch/
│   │       ├── __init__.py
│   │       └── batch_scraper.py
│   ├── models/
│   │   ├── __init__.py
│   │   ├── scraping.py        # Scraping-related models
│   │   ├── content.py         # Content processing models
│   │   └── responses.py       # Response models
│   ├── services/
│   │   ├── __init__.py
│   │   ├── scraping.py
│   │   ├── content.py
│   │   └── file.py
│   ├── utils/
│   │   ├── __init__.py
│   │   ├── validators.py
│   │   ├── helpers.py
│   │   └── exceptions.py
│   └── static/
│       ├── css/
│       ├── js/
│       └── templates/
│           └── dashboard.html
├── tests/
│   ├── __init__.py
│   ├── test_api/
│   ├── test_core/
│   └── conftest.py
├── scripts/
│   ├── start.sh
│   └── migrate.py
├── data/                      # Default data directories
│   ├── scraped_content/
│   ├── markdown_output/
│   ├── vector_db/
│   └── uploads/
├── Dockerfile
├── docker-compose.yml
├── requirements
├── .env.example
├── .gitignore
├── README.md
└── setup.py

````

---

## ⚡️ Quick Start

### 1. Clone the repository
```bash
git clone https://github.com/your-username/fastapi-web-scraper.git
cd fastapi-web-scraper
````

### 2. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate   # On Windows: .venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment

Copy `.env.example` to `.env` and adjust variables:

```bash
cp .env.example .env
```

### 5. Run the app

```bash
uvicorn app.main:app --reload
```

API will be available at:
👉 [http://localhost:8000](http://localhost:8000)
Interactive docs: [http://localhost:8000/docs](http://localhost:8000/docs)

---

## 🐳 Docker Setup

Build and run with Docker Compose:

```bash
docker compose up --build
```

---

## 🧪 Testing

Run tests with:

```bash
pytest
```

---

## 🛠 Example Usage

```python
from app.core.scraper.requests_scraper import create_fast_scraper
from app.core.scraper.selenium_scraper import create_stealth_selenium_scraper
from app.core.scraper.database import create_database_manager
from app.models.scraping import ScrapingRepository

# Quick setup
scraper = create_fast_scraper()
result = scraper.scrape_url("https://example.com")

# With database integration
db_manager = create_database_manager("scraping.db")
repository = ScrapingRepository(db_manager)
```

---

## 📜 License

MIT License.
Feel free to use and modify for your own projects.

---

## 👨‍💻 Author

Developed by **Mahmoud** ✨
Contributions, issues, and feature requests are welcome!

```

