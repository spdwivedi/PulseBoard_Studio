"""Phase 2 tests for PulseBoard Studio."""
from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient


def test_phase2_graph_persistence(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PULSEBOARD_DB_PATH", str(tmp_path / "pb_p2.db"))
    from app.main import app

    client = TestClient(app)
    created = client.post("/api/pipelines", json={"name": "Test DAG", "description": "DAG test"})
    assert created.status_code == 201
    pid = created.json()["pipeline"]["id"]

    # Update graph with new nodes and edges
    new_graph = {
        "nodes": [
            {"id": "node_1", "type": "source", "label": "Kafka Source", "latency": 10, "x": 50, "y": 100},
            {"id": "node_2", "type": "sink", "label": "Postgres Sink", "latency": 25, "x": 350, "y": 100},
        ],
        "edges": [
            {"from": "node_1", "to": "node_2"}
        ]
    }

    upd = client.put(f"/api/pipelines/{pid}", json={"graph": new_graph})
    assert upd.status_code == 200
    assert upd.json()["pipeline"]["graph"] == new_graph

    got = client.get(f"/api/pipelines/{pid}")
    assert got.status_code == 200
    assert got.json()["pipeline"]["graph"] == new_graph
