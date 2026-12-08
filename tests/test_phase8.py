"""Phase 8 tests for PulseBoard Studio (Portable JSON Import / Export & Schema Integrity Validator)."""
from __future__ import annotations

import importlib
from pathlib import Path
from fastapi.testclient import TestClient


def test_phase8_export_import_roundtrip_and_validation(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PULSEBOARD_DB_PATH", str(tmp_path / "pb_p8.db"))

    import app.db
    importlib.reload(app.db)
    app.db.init_db()

    import app.main
    importlib.reload(app.main)

    app_instance = app.main.app

    with TestClient(app_instance) as client:
        # 1. Create an initial pipeline with rules
        created = client.post(
            "/api/pipelines",
            json={
                "name": "Export Import Test Pipeline",
                "description": "Verification pipeline for Phase 8 bundle portability",
                "graph": {
                    "nodes": [
                        {"id": "n1", "label": "Source Input", "type": "source", "latency_ms": 15},
                        {"id": "n2", "label": "Sink Output", "type": "sink", "latency_ms": 10},
                    ],
                    "edges": [
                        {"id": "e1", "source": "n1", "target": "n2"}
                    ],
                },
            },
        )
        assert created.status_code == 201
        pid = created.json()["pipeline"]["id"]

        # Add a rule to the pipeline
        rule_res = client.post(
            f"/api/pipelines/{pid}/rules",
            json={
                "name": "Export Latency Guard",
                "condition_expr": "latency_ms > 20",
                "action_type": "notify",
            },
        )
        assert rule_res.status_code == 201

        # 2. Test GET /api/pipelines/{pid}/export
        export_res = client.get(f"/api/pipelines/{pid}/export")
        assert export_res.status_code == 200
        export_data = export_res.json()

        assert "version" in export_data
        assert export_data["version"] == "1.0"
        assert "pipeline" in export_data
        assert export_data["pipeline"]["name"] == "Export Import Test Pipeline"
        assert "rules" in export_data
        assert len(export_data["rules"]) == 1
        assert "checksum" in export_data
        assert len(export_data["checksum"]) == 64  # SHA-256 hex digest length

        # 3. Test POST /api/pipelines/import round-trip
        import_res = client.post("/api/pipelines/import", json=export_data)
        assert import_res.status_code in (200, 201)
        import_body = import_res.json()
        assert "pipeline" in import_body
        new_pid = import_body["pipeline"]["id"]
        assert new_pid != pid
        assert import_body["pipeline"]["name"] == "Export Import Test Pipeline"
        assert import_body.get("imported_rules", 0) == 1

        # Verify new pipeline and rules exist via standard endpoints
        new_pipeline_get = client.get(f"/api/pipelines/{new_pid}")
        assert new_pipeline_get.status_code == 200

        new_rules_get = client.get(f"/api/pipelines/{new_pid}/rules")
        assert new_rules_get.status_code == 200
        assert len(new_rules_get.json()["rules"]) == 1

        # 4. Test invalid payload and schema validation rejection (400 or 422)
        invalid_payloads = [
            {},  # Empty payload
            {"pipeline": {}},  # Missing pipeline name and graph
            {"pipeline": {"name": "Incomplete"}},  # Missing graph_json
            {"pipeline": {"name": "Bad Graph", "graph_json": "not-a-dict"}},  # Invalid graph structure
            {
                "pipeline": export_data["pipeline"],
                "checksum": "deadbeef" * 8,  # Invalid checksum mismatch
            },
        ]

        for bad_payload in invalid_payloads:
            bad_res = client.post("/api/pipelines/import", json=bad_payload)
            assert bad_res.status_code in (400, 422)