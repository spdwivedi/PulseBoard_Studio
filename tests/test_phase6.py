import pytest
import os
from fastapi.testclient import TestClient
from app.main import app

@pytest.fixture
def client(tmp_path):
    os.environ['PULSEBOARD_DB_PATH'] = str(tmp_path / 'pb_p6.db')
    return TestClient(app)

def test_phase6_telemetry_workflow(client):
    # Create a pipeline first to get a valid ID
    client.post("/api/pipelines", json={"name": "test-pipeline-phase6"})
    pipelines = client.get("/api/pipelines").json()["pipelines"]
    pid = pipelines[0]["id"]
    
    # 1. Clear telemetry initially
    res_clear = client.delete(f"/api/pipelines/{pid}/telemetry")
    assert res_clear.status_code in [200, 204]
    
    # 2. Emit telemetry pulses of different levels
    levels = ["INFO", "WARN", "ERROR", "INFO"]
    for idx, lvl in enumerate(levels):
        payload = {
            "level": lvl,
            "message": f"Test message {idx} at level {lvl}",
            "metric_val": 12.5 + idx * 5.0
        }
        res_emit = client.post(f"/api/pipelines/{pid}/telemetry/emit", json=payload)
        assert res_emit.status_code in [200, 201]
        data = res_emit.json()["event"]
        assert data["level"] == lvl

    # 3. GET telemetry with level=ALL
    res_all = client.get(f"/api/pipelines/{pid}/telemetry?level=ALL")
    assert res_all.status_code == 200
    items_all = res_all.json()["events"]
    assert len(items_all) >= 4

    # 4. GET telemetry with level=WARN filtering
    res_warn = client.get(f"/api/pipelines/{pid}/telemetry?level=WARN")
    assert res_warn.status_code == 200
    items_warn = res_warn.json()["events"]
    for item in items_warn:
        assert item["level"] == "WARN"

    # 5. GET telemetry with level=ERROR filtering
    res_error = client.get(f"/api/pipelines/{pid}/telemetry?level=ERROR")
    assert res_error.status_code == 200
    items_error = res_error.json()["events"]
    for item in items_error:
        assert item["level"] == "ERROR"

    # 6. DELETE telemetry clear endpoint
    res_clear_again = client.delete(f"/api/pipelines/{pid}/telemetry")
    assert res_clear_again.status_code in [200, 204]

    res_empty = client.get(f"/api/pipelines/{pid}/telemetry?level=ALL")
    assert res_empty.status_code == 200
    assert len(res_empty.json()["events"]) == 0