"""Phase 3 tests for PulseBoard Studio DAG validation, cycle detection, and execution."""
from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient


def test_phase3_dag_validation_cycle_rejection_and_execution(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PULSEBOARD_DB_PATH", str(tmp_path / "pb_p3.db"))
    from app.main import app

    client = TestClient(app)
    pid = client.get("/api/pipelines").json()["pipelines"][0]["id"]

    val = client.post(f"/api/pipelines/{pid}/validate")
    assert val.status_code == 200
    assert val.json()["valid"] is True
    assert val.json()["order"] == ["n1", "n2", "n3", "n4"]
    assert val.json()["estimated_ms"] > 0

    run = client.post(f"/api/pipelines/{pid}/execute")
    assert run.status_code == 200
    assert run.json()["status"] == "completed"
    assert len(run.json()["steps"]) == 4

    runs = client.get(f"/api/pipelines/{pid}/runs").json()["runs"]
    assert len(runs) == 1

    # Cycle rejection test
    cyc = client.post(
        "/api/pipelines",
        json={
            "name": "Cyclic Test",
            "graph": {
                "nodes": [{"id": "a", "label": "A", "latency_ms": 10}, {"id": "b", "label": "B", "latency_ms": 10}],
                "edges": [{"id": "e1", "source": "a", "target": "b"}, {"id": "e2", "source": "b", "target": "a"}],
            },
        },
    ).json()["pipeline"]["id"]
    v_cyc = client.post(f"/api/pipelines/{cyc}/validate").json()
    assert v_cyc["valid"] is False
    assert set(v_cyc["cycles"]) == {"a", "b"}
    assert client.post(f"/api/pipelines/{cyc}/execute").status_code == 400
