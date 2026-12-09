import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_phase5_rules_lifecycle():
    # 1. Create a pipeline first to attach rules
    pipeline_resp = client.post("/api/pipelines", json={
        "name": "Phase5 Test Pipeline",
        "description": "Pipeline for testing rules engine"
    })
    assert pipeline_resp.status_code in (200, 201)
    pipeline_data = pipeline_resp.json()
    pid = pipeline_data.get("id") or pipeline_data.get("pipeline_id")

    # 2. Create a rule
    rule_payload = {
        "name": "High Latency Alert",
        "condition_expr": "latency_ms > 500",
        "action_type": "notify"
    }
    create_rule_resp = client.post(f"/api/pipelines/{pid}/rules", json=rule_payload)
    assert create_rule_resp.status_code in (200, 201)
    rule_data = create_rule_resp.json()
    rid = rule_data.get("id") or rule_data.get("rule_id")
    assert rule_data["name"] == "High Latency Alert"
    assert rule_data["condition_expr"] == "latency_ms > 500"
    assert rule_data["action_type"] == "notify"

    # 3. List rules
    list_resp = client.get(f"/api/pipelines/{pid}/rules")
    assert list_resp.status_code == 200
    rules = list_resp.json()
    assert isinstance(rules, list)
    assert any(r["id"] == rid or r.get("rule_id") == rid for r in rules)

    # 4. Toggle rule
    toggle_resp = client.patch(f"/api/rules/{rid}/toggle")
    assert toggle_resp.status_code == 200
    toggled_data = toggle_resp.json()
    assert toggled_data.get("is_enabled") is False or toggled_data.get("enabled") is False

    # Toggle back on for evaluation
    client.patch(f"/api/rules/{rid}/toggle")

    # 5. Evaluate rules against run metrics
    eval_resp = client.post(f"/api/pipelines/{pid}/rules/evaluate")
    assert eval_resp.status_code == 200
    eval_data = eval_resp.json()
    assert "triggered" in eval_data or "results" in eval_data or "triggered_actions" in eval_data

    # 6. Delete rule
    del_resp = client.delete(f"/api/rules/{rid}")
    assert del_resp.status_code == 200
    
    # Verify deletion
    list_after = client.get(f"/api/pipelines/{pid}/rules").json()
    assert not any(r["id"] == rid or r.get("rule_id") == rid for r in list_after)
