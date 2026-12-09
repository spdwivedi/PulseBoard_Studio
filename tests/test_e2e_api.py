import pytest
from fastapi.testclient import TestClient
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_path = tmp_path / "pb_e2e.db"
    monkeypatch.setenv("PULSEBOARD_DB_PATH", str(db_path))
    with TestClient(app) as c:
        yield c


def _sample_graph():
    return {
        "nodes": [
            {"id": "n1", "type": "source", "label": "Ingest", "x": 80, "y": 100},
            {"id": "n2", "type": "transform", "label": "Clean", "x": 260, "y": 100},
            {"id": "n3", "type": "sink", "label": "Store", "x": 440, "y": 100},
        ],
        "edges": [
            {"id": "e1", "source": "n1", "target": "n2"},
            {"id": "e2", "source": "n2", "target": "n3"},
        ],
    }


def test_api_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["db_mode"].lower() == "wal"


def test_pipelines_crud_and_dag_run(client):
    payload = {"name": "E2E Pipeline", "description": "Full CRUD test", "graph": _sample_graph()}
    res = client.post("/api/pipelines", json=payload)
    assert res.status_code == 201
    pid = res.json()["pipeline"]["id"]

    list_res = client.get("/api/pipelines")
    assert list_res.status_code == 200
    assert any(p["id"] == pid for p in list_res.json()["pipelines"])

    upd_res = client.put(f"/api/pipelines/{pid}", json={"name": "E2E Updated", "graph": _sample_graph()})
    assert upd_res.status_code == 200
    assert upd_res.json()["pipeline"]["name"] == "E2E Updated"

    val_res = client.post(f"/api/pipelines/{pid}/validate")
    assert val_res.status_code == 200
    assert val_res.json()["valid"] is True

    exec_res = client.post(f"/api/pipelines/{pid}/execute")
    assert exec_res.status_code == 200
    assert exec_res.json()["status"] == "completed"
    assert exec_res.json()["run_id"] >= 1

    runs_res = client.get(f"/api/pipelines/{pid}/runs")
    assert runs_res.status_code == 200
    assert len(runs_res.json()["runs"]) >= 1

    del_res = client.delete(f"/api/pipelines/{pid}")
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True


def test_snapshots(client):
    res = client.post("/api/pipelines", json={"name": "E2E Snap", "graph": _sample_graph()})
    assert res.status_code == 201
    pid = res.json()["pipeline"]["id"]

    create_snap = client.post(f"/api/pipelines/{pid}/snapshots", json={"label": "v1"})
    assert create_snap.status_code == 201
    snap_data = create_snap.json()
    assert snap_data["id"] >= 1
    assert snap_data["label"] == "v1"

    res_snap = client.get(f"/api/pipelines/{pid}/snapshots")
    assert res_snap.status_code == 200
    assert "snapshots" in res_snap.json()
    assert any(s["id"] == snap_data["id"] for s in res_snap.json()["snapshots"])


def test_rules(client):
    res = client.post("/api/pipelines", json={"name": "E2E Rule", "graph": _sample_graph()})
    assert res.status_code == 201
    pid = res.json()["pipeline"]["id"]

    res_rule = client.post(
        f"/api/pipelines/{pid}/rules",
        json={"name": "High Latency", "condition_expr": "latency_ms > 50", "action_type": "notify"},
    )
    assert res_rule.status_code in (200, 201)
    assert "rule" in res_rule.json()

    list_rules = client.get(f"/api/pipelines/{pid}/rules")
    assert list_rules.status_code == 200
    assert len(list_rules.json()["rules"]) == 1


def test_telemetry(client):
    res = client.post("/api/pipelines", json={"name": "E2E Tel", "graph": _sample_graph()})
    assert res.status_code == 201
    pid = res.json()["pipeline"]["id"]

    emit_res = client.post(
        f"/api/pipelines/{pid}/telemetry/emit",
        json={"level": "INFO", "message": "pipeline started", "metric_val": 12.5},
    )
    assert emit_res.status_code == 201
    assert emit_res.json()["event"]["level"] == "INFO"

    res_tel = client.get(f"/api/pipelines/{pid}/telemetry")
    assert res_tel.status_code == 200
    assert "events" in res_tel.json()
    assert len(res_tel.json()["events"]) >= 1

    clr_res = client.delete(f"/api/pipelines/{pid}/telemetry")
    assert clr_res.status_code == 204
    assert client.get(f"/api/pipelines/{pid}/telemetry").json()["events"] == []


def test_templates(client):
    res = client.get("/api/templates")
    assert res.status_code == 200
    templates = res.json()["templates"]
    assert len(templates) >= 1


def test_export_import(client):
    res = client.post("/api/pipelines", json={"name": "E2E Exp", "graph": _sample_graph()})
    assert res.status_code == 201
    pid = res.json()["pipeline"]["id"]

    res_exp = client.get(f"/api/pipelines/{pid}/export")
    assert res_exp.status_code == 200
    bundle = res_exp.json()
    assert "checksum" in bundle

    import_res = client.post("/api/pipelines/import", json=bundle)
    assert import_res.status_code in (200, 201)


def test_stats(client):
    res = client.post("/api/pipelines", json={"name": "E2E Stats", "graph": _sample_graph()})
    assert res.status_code == 201
    pid = res.json()["pipeline"]["id"]

    res_stats = client.get(f"/api/pipelines/{pid}/stats")
    assert res_stats.status_code == 200
    stats = res_stats.json()
    assert stats["pipeline_id"] == pid
    assert stats["node_count"] == 3
    assert stats["edge_count"] == 2


def test_system_summary(client):
    res = client.get("/api/system/summary")
    assert res.status_code == 200
    data = res.json()
    for key in ["pipelines", "total_nodes", "runs", "rules", "telemetry_events"]:
        assert key in data
        assert isinstance(data[key], int)
