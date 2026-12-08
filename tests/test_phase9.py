"""Phase 9 tests: Pipeline Stats accuracy."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


def test_phase9_pipeline_stats(tmp_path: Path) -> None:
    os.environ["PULSEBOARD_DB_PATH"] = str(tmp_path / "pb_p9.db")
    with TestClient(app) as client:
        pid = client.get("/api/pipelines").json()["pipelines"][0]["id"]
        client.post(
            f"/api/pipelines/{pid}/rules",
            json={"name": "Stat Rule", "condition_expr": "latency_ms > 10", "action_type": "notify"},
        )
        client.post(f"/api/pipelines/{pid}/execute")

        res = client.get(f"/api/pipelines/{pid}/stats")
        assert res.status_code == 200
        body = res.json()
        assert body["pipeline_id"] == pid
        assert body["node_count"] == 4
        assert body["edge_count"] == 3
        assert body["rule_count"] == 1
        assert body["run_count"] == 1
        assert body["avg_duration_ms"] > 0
        assert body["pass_rate"] == 100.0
