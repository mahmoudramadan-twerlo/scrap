# tests/test_api/test_api.py
import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health_check():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert "status" in response.json()

def test_create_scraping_task():
    task_data = {
        "base_url": "https://httpbin.org/get",
        "max_pages": 1,
        "use_selenium": False
    }
    response = client.post("/api/scraping/", json=task_data)
    assert response.status_code == 200
    assert "task_id" in response.json()