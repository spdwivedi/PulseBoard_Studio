"""Phase 7 tests: Pipeline Templates Library & One-Click Blueprint Cloning."""
from __future__ import annotations

import os
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


def test_phase7_templates_list_and_instantiate(tmp_path: Path) -> None:
    os.environ["PULSEBOARD_DB_PATH"] = str(tmp_path / "pb_p7.db")
    with TestClient(app) as client:
        res = client.get("/api/templates")
        assert res.status_code == 200
        tpls = res.json()["templates"]
        ids = {t["id"] for t in tpls}
        assert {"etl", "ml-fanout", "incident-remediation"}.issubset(ids)

        inst = client.post("/api/templates/etl/instantiate")
        assert inst.status_code == 201
        pipe = inst.json()["pipeline"]
        assert pipe["name"] == "ETL Data Lakehouse"
        assert len(pipe["graph"]["nodes"]) == 4

        # Verify cloned pipeline validates and executes cleanly
        val = client.post(f"/api/pipelines/{pipe['id']}/validate").json()
        assert val["valid"] is True
        ex = client.post(f"/api/pipelines/{pipe['id']}/execute")
        assert ex.status_code == 200
        assert ex.json()["status"] == "completed"
