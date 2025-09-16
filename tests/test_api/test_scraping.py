# tests/test_api/test_scraping.py
import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_create_scraping_task():
    response = client.post(
        "/api/v1/scrape",
        json={
            "base_url": "https://example.com",
            "max_pages": 10,
            "use_selenium": False
        }
    )
    assert response.status_code == 200
    assert "task_id" in response.json()