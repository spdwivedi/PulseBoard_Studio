import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

@pytest.fixture(autouse=True)
def setup_test_db(tmp_path):
    db_path = tmp_path / "test_pulseboard.db"
    os.environ["PULSEBOARD_DB_PATH"] = f"sqlite+aiosqlite:///{db_path}"
    from app.db import engine
    yield
    # Cleanup engine connections

def test_health_and_wal():
    from app.main import app
    with TestClient(app) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["app"] == "PulseBoard Studio"
        assert data["db_mode"] in ["wal", "memory"]

def test_seeded_pipeline():
    from app.main import app
    with TestClient(app) as client:
        response = client.get("/api/pipelines")
        assert response.status_code == 200
        pipelines = response.json()
        assert len(pipelines) >= 1
        assert pipelines[0]["name"] == "Order Fulfillment DAG"

def test_crud_lifecycle():
    from app.main import app
    with TestClient(app) as client:
        # Create
        create_res = client.post("/api/pipelines", json={
            "name": "Test DAG Pipeline",
            "description": "Integration test pipeline",
            "graph": {"nodes": [{"id": "n1", "label": "Test Node"}]}
        })
        assert create_res.status_code == 201
        created = create_res.json()
        pid = created["id"]
        assert created["name"] == "Test DAG Pipeline"

        # Read Detail
        get_res = client.get(f"/api/pipelines/{pid}")
        assert get_res.status_code == 200
        assert get_res.json()["description"] == "Integration test pipeline"

        # Update
        update_res = client.put(f"/api/pipelines/{pid}", json={
            "name": "Updated DAG Name",
            "description": "Updated description"
        })
        assert update_res.status_code == 200
        assert update_res.json()["name"] == "Updated DAG Name"

        # Delete
        del_res = client.delete(f"/api/pipelines/{pid}")
        assert del_res.status_code == 204

        # Verify deletion
        not_found_res = client.get(f"/api/pipelines/{pid}")
        assert not_found_res.status_code == 404