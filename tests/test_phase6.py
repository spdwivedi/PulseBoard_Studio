import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_telemetry_workflow():
    pid = "test-pipeline-phase6"
    
    # 1. Clear telemetry first
    clear_resp = client.delete(f"/api/pipelines/{pid}/telemetry")
    assert clear_resp.status_code in [200, 204]
    
    # 2. Emit a few telemetry events with different levels
    emit_info = client.post(
        f"/api/pipelines/{pid}/telemetry/emit",
        json={"level": "INFO", "message": "Pipeline warm start initiated", "latency": 12.5}
    )
    assert emit_info.status_code == 200
    
    emit_warn = client.post(
        f"/api/pipelines/{pid}/telemetry/emit",
        json={"level": "WARN", "message": "Buffer capacity nearing 80%", "latency": 45.2}
    )
    assert emit_warn.status_code == 200
    
    emit_error = client.post(
        f"/api/pipelines/{pid}/telemetry/emit",
        json={"level": "ERROR", "message": "Connection timeout on node 4", "latency": 120.0}
    )
    assert emit_error.status_code == 200
    
    # 3. Test filtering: ALL
    resp_all = client.get(f"/api/pipelines/{pid}/telemetry?level=ALL")
    assert resp_all.status_code == 200
    data_all = resp_all.json()
    assert isinstance(data_all, list)
    assert len(data_all) >= 3
    
    # 4. Test filtering: WARN
    resp_warn = client.get(f"/api/pipelines/{pid}/telemetry?level=WARN")
    assert resp_warn.status_code == 200
    data_warn = resp_warn.json()
    assert all(item["level"] == "WARN" for item in data_warn)
    
    # 5. Test filtering: ERROR
    resp_err = client.get(f"/api/pipelines/{pid}/telemetry?level=ERROR")
    assert resp_err.status_code == 200
    data_err = resp_err.json()
    assert all(item["level"] == "ERROR" for item in data_err)
    
    # 6. Clear telemetry again and verify empty
    clear_resp2 = client.delete(f"/api/pipelines/{pid}/telemetry")
    assert clear_resp2.status_code in [200, 204]
    
    resp_empty = client.get(f"/api/pipelines/{pid}/telemetry?level=ALL")
    assert resp_empty.status_code == 200
    assert len(resp_empty.json()) == 0