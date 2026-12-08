"""Phase 1 tests for PulseBoard Studio."""
from __future__ import annotations

import importlib
from pathlib import Path
from fastapi.testclient import TestClient


def test_phase1_health_wal_and_pipeline_crud(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PULSEBOARD_DB_PATH", str(tmp_path / "pb_p1.db"))
    import app.db
    importlib.reload(app.db)
    app.db.init_db()

    import app.main
    importlib.reload(app.main)
    from app.main import app

    with TestClient(app) as client:
        h = client.get("/api/health")
        assert h.status_code == 200
        body = h.json()
        assert body["status"] == "ok"
        assert body["db_mode"] == "wal"

        listed = client.get("/api/pipelines")
        assert listed.status_code == 200
        assert len(listed.json()["pipelines"]) == 1
        assert listed.json()["pipelines"][0]["name"] == "Order Fulfillment DAG"

        created = client.post("/api/pipelines", json={"name": "Fraud Pipeline", "description": "Real-time scoring"})
        assert created.status_code == 201
        pid = created.json()["pipeline"]["id"]

        got = client.get(f"/api/pipelines/{pid}")
        assert got.status_code == 200
        assert got.json()["pipeline"]["name"] == "Fraud Pipeline"

        upd = client.put(f"/api/pipelines/{pid}", json={"name": "Fraud Pipeline v2"})
        assert upd.status_code == 200
        assert upd.json()["pipeline"]["name"] == "Fraud Pipeline v2"

        deleted = client.delete(f"/api/pipelines/{pid}")
        assert deleted.status_code == 200
        assert deleted.json()["deleted"] is True