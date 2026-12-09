import json
import os
import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path):
    db_path = tmp_path / "test_pulseboard.db"
    os.environ["PULSEBOARD_DB_PATH"] = f"sqlite+aiosqlite:///{db_path}"
    from app.db import engine
    yield


def test_pipeline_node_edge_persistence():
    from app.main import app
    with TestClient(app) as client:
        response = client.get("/api/pipelines")
        assert response.status_code == 200
        pipelines = response.json()

        if len(pipelines) > 0:
            pid = pipelines[0]["id"]
        else:
            create_res = client.post("/api/pipelines", json={"name": "Test Pipeline"})
            assert create_res.status_code == 201
            pid = create_res.json()["id"]

        get_res = client.get(f"/api/pipelines/{pid}")
        assert get_res.status_code == 200
        pipeline_data = get_res.json()

        graph = json.loads(pipeline_data.get("graph_json") or "{}")
        nodes = list(graph.get("nodes", []))
        edges = list(graph.get("edges", []))

        new_source = {
            "id": "node_test_source_1",
            "label": "Test Source",
            "type": "source",
            "latency": "15ms",
            "x": 100,
            "y": 100,
        }
        new_sink = {
            "id": "node_test_sink_1",
            "label": "Test Sink",
            "type": "sink",
            "latency": "10ms",
            "x": 420,
            "y": 100,
        }
        new_edge = {
            "id": "edge_test_1",
            "source": "node_test_source_1",
            "target": "node_test_sink_1",
        }
        nodes.extend([new_source, new_sink])
        edges.append(new_edge)

        updated_payload = {
            "name": pipeline_data.get("name", "Test Pipeline"),
            "description": pipeline_data.get("description", ""),
            "graph": {
                "nodes": nodes,
                "edges": edges,
            },
        }

        put_res = client.put(f"/api/pipelines/{pid}", json=updated_payload)
        assert put_res.status_code == 200

        verify_res = client.get(f"/api/pipelines/{pid}")
        assert verify_res.status_code == 200
        data = verify_res.json()
        res_graph = json.loads(data.get("graph_json") or "{}")
        node_ids = [n["id"] for n in res_graph.get("nodes", [])]
        edge_pairs = [(e.get("source"), e.get("target")) for e in res_graph.get("edges", [])]
        assert "node_test_source_1" in node_ids
        assert "node_test_sink_1" in node_ids
        assert ("node_test_source_1", "node_test_sink_1") in edge_pairs
