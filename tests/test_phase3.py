import json
import os
import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path):
    db_path = tmp_path / "test_pulseboard_p3.db"
    os.environ["PULSEBOARD_DB_PATH"] = f"sqlite+aiosqlite:///{db_path}"
    from app.db import engine
    yield


def test_dag_validation_and_cycle_rejection():
    from app.main import app

    with TestClient(app) as client:
        # Create a valid DAG pipeline
        valid_graph = {
            "nodes": [
                {"id": "n1", "label": "Source", "type": "source", "latency": "10ms"},
                {"id": "n2", "label": "Transform", "type": "process", "latency": "20ms"},
                {"id": "n3", "label": "Sink", "type": "sink", "latency": "5ms"},
            ],
            "edges": [
                {"source": "n1", "target": "n2"},
                {"source": "n2", "target": "n3"},
            ],
        }
        res_create_valid = client.post(
            "/api/pipelines",
            json={"name": "Valid DAG", "graph": valid_graph},
        )
        assert res_create_valid.status_code == 201
        valid_pid = res_create_valid.json()["id"]

        # Validate valid DAG
        res_val = client.post(f"/api/pipelines/{valid_pid}/validate")
        assert res_val.status_code == 200
        val_data = res_val.json()
        assert val_data.get("valid") is True
        assert len(val_data.get("order", [])) == 3
        assert len(val_data.get("cycles", [])) == 0

        # Create a cyclic DAG pipeline (n1 -> n2 -> n3 -> n1)
        cyclic_graph = {
            "nodes": [
                {"id": "n1", "label": "A", "type": "source"},
                {"id": "n2", "label": "B", "type": "process"},
                {"id": "n3", "label": "C", "type": "process"},
            ],
            "edges": [
                {"source": "n1", "target": "n2"},
                {"source": "n2", "target": "n3"},
                {"source": "n3", "target": "n1"},
            ],
        }
        res_create_cyclic = client.post(
            "/api/pipelines",
            json={"name": "Cyclic DAG", "graph": cyclic_graph},
        )
        assert res_create_cyclic.status_code == 201
        cyclic_pid = res_create_cyclic.json()["id"]

        # Validate cyclic DAG
        res_val_cyclic = client.post(f"/api/pipelines/{cyclic_pid}/validate")
        assert res_val_cyclic.status_code in [200, 400]
        val_cyclic_data = res_val_cyclic.json()
        if res_val_cyclic.status_code == 200:
            assert val_cyclic_data.get("valid") is False
            assert len(val_cyclic_data.get("cycles", [])) > 0
        else:
            assert "cycle" in str(val_cyclic_data).lower() or "detail" in val_cyclic_data


def test_dag_execution_and_run_history():
    from app.main import app

    with TestClient(app) as client:
        # Create pipeline
        graph = {
            "nodes": [
                {"id": "ingest", "label": "Ingest", "type": "source"},
                {"id": "sink", "label": "Sink", "type": "sink"},
            ],
            "edges": [{"source": "ingest", "target": "sink"}],
        }
        create_res = client.post(
            "/api/pipelines", json={"name": "Exec Pipeline", "graph": graph}
        )
        assert create_res.status_code == 201
        pid = create_res.json()["id"]

        # Execute pipeline
        exec_res = client.post(f"/api/pipelines/{pid}/execute")
        assert exec_res.status_code == 200
        exec_data = exec_res.json()
        assert "run_id" in exec_data or "id" in exec_data
        assert exec_data.get("status") in ["success", "completed"]

        # Query run history
        runs_res = client.get(f"/api/pipelines/{pid}/runs")
        assert runs_res.status_code == 200
        runs = runs_res.json()
        assert isinstance(runs, list)
        assert len(runs) >= 1
        assert runs[0]["pipeline_id"] == pid


def test_dag_disconnected_and_latency():
    from app.main import app

    with TestClient(app) as client:
        graph = {
            "nodes": [
                {"id": "n1", "label": "A", "type": "source", "latency": "15ms"},
                {"id": "n2", "label": "B", "type": "sink", "latency": "25ms"},
                {"id": "n3", "label": "Orphan", "type": "process", "latency": "10ms"},
            ],
            "edges": [{"source": "n1", "target": "n2"}],
        }
        res_create = client.post(
            "/api/pipelines", json={"name": "Disconnected Graph", "graph": graph}
        )
        assert res_create.status_code == 201
        pid = res_create.json()["id"]

        res_val = client.post(f"/api/pipelines/{pid}/validate")
        assert res_val.status_code == 200
        val_data = res_val.json()
        assert val_data.get("valid") is True
        assert val_data.get("estimated_latency_ms", 0) > 0