import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db import get_db

@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c

def test_health_check(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"

def test_pipeline_export_import_roundtrip(client):
    # 1. Create a pipeline first
    create_res = client.post("/api/pipelines", json={
        "name": "Export Import Test Pipeline",
        "description": "Pipeline for testing portable JSON bundles",
        "graph": {
            "nodes": [
                {"id": "src", "label": "Source Node", "type": "source"},
                {"id": "snk", "label": "Sink Node", "type": "sink"}
            ],
            "edges": [
                {"source": "src", "target": "snk"}
            ]
        }
    })
    assert create_res.status_code == 201
    created_pipeline = create_res.json()
    pid = created_pipeline["id"]

    # 2. Add a rule to the pipeline
    rule_res = client.post(f"/api/pipelines/{pid}/rules", json={
        "name": "Test Rule",
        "condition_expr": "latency_ms > 100",
        "action_type": "notify"
    })
    assert rule_res.status_code == 200

    # 3. Export the portable JSON bundle
    export_res = client.get(f"/api/pipelines/{pid}/export")
    assert export_res.status_code == 200
    bundle = export_res.json()

    # Verify bundle structure
    assert "version" in bundle
    assert bundle["version"] == "1.0"
    assert "pipeline" in bundle
    assert "rules" in bundle
    assert "checksum" in bundle
    assert bundle["pipeline"]["name"] == "Export Import Test Pipeline"
    assert len(bundle["rules"]) == 1

    # 4. Import the bundle back into the system as a new pipeline
    import_res = client.post("/api/pipelines/import", json=bundle)
    assert import_res.status_code in [200, 201]
    imported_data = import_res.json()
    assert "id" in imported_data
    new_pid = imported_data["id"]
    assert new_pid != pid
    assert imported_data["name"] == "Export Import Test Pipeline"

    # 5. Verify imported rules exist on the new pipeline
    rules_res = client.get(f"/api/pipelines/{new_pid}/rules")
    assert rules_res.status_code == 200
    imported_rules = rules_res.json()
    assert len(imported_rules) == 1
    assert imported_rules[0]["name"] == "Test Rule"

def test_invalid_payload_rejection(client):
    # Test missing required bundle fields or invalid checksum/schema
    invalid_bundles = [
        {},
        {"version": "1.0"},
        {"version": "1.0", "pipeline": {"name": "Incomplete"}},
        {"version": "1.0", "pipeline": {"name": "Bad Checksum"}, "rules": [], "checksum": "invalid_checksum_hash"}
    ]

    for bad_payload in invalid_bundles:
        res = client.post("/api/pipelines/import", json=bad_payload)
        assert res.status_code in [400, 422]