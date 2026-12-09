import json
import os
import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def setup_test_db(tmp_path):
    db_path = tmp_path / "test_pulseboard_p4.db"
    os.environ["PULSEBOARD_DB_PATH"] = f"sqlite+aiosqlite:///{db_path}"
    from app.db import engine
    yield


def test_snapshot_create_list_restore():
    from app.main import app

    with TestClient(app) as client:
        # 1. Create a base pipeline
        initial_graph = {
            "nodes": [
                {"id": "n1", "label": "Start", "type": "source"},
                {"id": "n2", "label": "End", "type": "sink"}
            ],
            "edges": [
                {"source": "n1", "target": "n2"}
            ]
        }
        create_res = client.post(
            "/api/pipelines",
            json={"name": "Snapshot Test Pipeline", "graph": initial_graph}
        )
        assert create_res.status_code == 201
        pid = create_res.json()["id"]

        # 2. Create a snapshot checkpoint
        snapshot_payload = {
            "label": "v1.0 Checkpoint",
            "graph_state": json.dumps(initial_graph)
        }
        snap_create_res = client.post(f"/api/pipelines/{pid}/snapshots", json=snapshot_payload)
        assert snap_create_res.status_code in [200, 201]
        snap_data = snap_create_res.json()
        snap_id = snap_data["id"]
        assert snap_data["pipeline_id"] == pid
        assert snap_data["label"] == "v1.0 Checkpoint"

        # 3. List snapshots for the pipeline
        snap_list_res = client.get(f"/api/pipelines/{pid}/snapshots")
        assert snap_list_res.status_code == 200
        snapshots = snap_list_res.json()
        assert isinstance(snapshots, list)
        assert len(snapshots) >= 1
        assert any(s["id"] == snap_id for s in snapshots)

        # 4. Modify pipeline graph state (simulating node mutation)
        modified_graph = {
            "nodes": [
                {"id": "n1", "label": "Start", "type": "source"},
                {"id": "n2", "label": "Middle", "type": "process"},
                {"id": "n3", "label": "End", "type": "sink"}
            ],
            "edges": [
                {"source": "n1", "target": "n2"},
                {"source": "n2", "target": "n3"}
            ]
        }
        update_res = client.put(
            f"/api/pipelines/{pid}",
            json={"name": "Snapshot Test Pipeline", "graph": modified_graph}
        )
        assert update_res.status_code == 200
        assert "n3" in update_res.json()["graph_json"]

        # 5. Restore snapshot back to initial checkpoint
        restore_payload = {"snapshot_id": snap_id}
        restore_res = client.post(f"/api/pipelines/{pid}/snapshots/restore", json=restore_payload)
        assert restore_res.status_code == 200
        restored_pipeline = restore_res.json()

        # 6. Verify pipeline graph has been restored to v1.0 state
        res_graph = json.loads(restored_pipeline.get("graph_json") or "{}")
        node_ids = [n["id"] for n in res_graph.get("nodes", [])]
        assert "n1" in node_ids
        assert "n2" in node_ids
        assert "n3" not in node_ids
        assert len(node_ids) == 2