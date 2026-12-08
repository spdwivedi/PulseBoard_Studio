"""Phase 5 tests: Automation Rules Engine (safe evaluator, CRUD, toggle, trigger telemetry)."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


def test_phase5_rules_crud_and_safe_eval(tmp_path: Path) -> None:
    os.environ["PULSEBOARD_DB_PATH"] = str(tmp_path / "pb_p5.db")
    with TestClient(app) as client:
        pid = client.get("/api/pipelines").json()["pipelines"][0]["id"]

        # Reject unsafe expression
        bad = client.post(
            f"/api/pipelines/{pid}/rules",
            json={"name": "Bad", "condition_expr": "__import__('os').system('echo x')", "action_type": "notify"},
        )
        assert bad.status_code == 400

        # Create valid rule
        r1 = client.post(
            f"/api/pipelines/{pid}/rules",
            json={"name": "High Latency Alert", "condition_expr": "latency_ms > 10", "action_type": "notify"},
        )
        assert r1.status_code == 201
        rid = r1.json()["rule"]["id"]

        # List rules
        lst = client.get(f"/api/pipelines/{pid}/rules").json()["rules"]
        assert any(r["id"] == rid and r["enabled"] is True for r in lst)

        # Evaluate rules -> triggers telemetry
        ev = client.post(f"/api/pipelines/{pid}/rules/evaluate")
        assert ev.status_code == 200
        body = ev.json()
        assert body["evaluated"] == 1
        assert body["triggered_count"] == 1
        assert body["triggered"][0]["rule_id"] == rid

        # Toggle off -> no longer evaluated
        tg = client.patch(f"/api/rules/{rid}/toggle")
        assert tg.status_code == 200
        assert tg.json()["rule"]["enabled"] is False
        ev2 = client.post(f"/api/pipelines/{pid}/rules/evaluate").json()
        assert ev2["evaluated"] == 0
        assert ev2["triggered_count"] == 0

        # Delete rule
        dl = client.delete(f"/api/rules/{rid}")
        assert dl.status_code == 200
        assert dl.json()["deleted"] is True
