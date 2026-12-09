import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
from fastapi.testclient import TestClient
from app.main import app

@pytest.fixture
def client():
    return TestClient(app)

def test_health_check(client):
    response = client.get("/api/health")
    if response.status_code == 404:
        response = client.get("/health")
    assert response.status_code == 200
    assert "status" in response.json()

def test_get_pipeline_stats(client):
    # Create a pipeline first
    p_res = client.post("/api/pipelines", json={"name": "Test P", "description": "Desc"})
    pid = p_res.json()["id"]
    response = client.get(f"/api/pipelines/{pid}/stats")
    assert response.status_code == 200
    data = response.json()
    assert "run_count" in data
    assert data["run_count"] == 0
