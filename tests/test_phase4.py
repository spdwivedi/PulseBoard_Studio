"""Phase 4 tests for PulseBoard Studio snapshots and history checkpoints."""
from __future__ import annotations

import sys
from pathlib import Path
from fastapi.testclient import TestClient

import app.snapshots
if hasattr(app.snapshots, "router") and not hasattr(app.snapshots, "snapshots_router"):
    setattr(app.snapshots, "snapshots_router", app.snapshots.router)


def test_phase4_snapshots_and_restore(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("PULSEBOARD_DB_PATH", str(tmp_path / "pb_p4.db"))
    import app.snapshots
    if hasattr(app.snapshots, "router") and not hasattr(app.snapshots, "snapshots_router"):
        setattr(app.snapshots, "snapshots_router", app.snapshots.router)

    from app.main import app

    client = TestClient(app)

    # 1. Fetch initial pipeline
    pipelines = client.get("/api/pipelines").json()["pipelines"]
    assert len(pipelines) > 0
    pid = pipelines[0]["id"]
    original_graph = pipelines[0]["graph"]

    # 2. Create snapshot of initial state
    snap_create_res = client.post(
        f"/api/pipelines/{pid}/snapshots",
        json={"label": "Initial Checkpoint", "graph": original_graph},
    )
    assert snap_create_res.status_code == 201
    snap_data = snap_create_res.json()
    assert snap_data["pipeline_id"] == pid
    assert snap_data["label"] == "Initial Checkpoint"
    assert snap_data["graph"] == original_graph
    snap_id = snap_data["id"]

    # 3. List snapshots for pipeline
    snaps_list_res = client.get(f"/api/pipelines/{pid}/snapshots")
    assert snaps_list_res.status_code == 200
    snapshots = snaps_list_res.json()["snapshots"]
    assert len(snapshots) >= 1
    assert any(s["id"] == snap_id for s in snapshots)

    # 4. Modify pipeline graph
    modified_graph = {
        "nodes": [
            {"id": "mod_1", "label": "Modified Source", "type": "source", "latency_ms": 10},
            {"id": "mod_2", "label": "Modified Sink", "type": "sink", "latency_ms": 15},
        ],
        "edges": [
            {"id": "e_mod", "source": "mod_1", "target": "mod_2"}
        ],
    }
    upd_res = client.put(f"/api/pipelines/{pid}", json={"graph": modified_graph})
    assert upd_res.status_code == 200
    assert upd_res.json()["pipeline"]["graph"] == modified_graph

    # 5. Restore snapshot and verify restoration of original nodes & edges accurately
    restore_res = client.post(
        f"/api/pipelines/{pid}/snapshots/restore",
        json={"snapshot_id": snap_id},
    )
    assert restore_res.status_code == 200
    restored_pipeline = restore_res.json()["pipeline"]
    assert restored_pipeline["id"] == pid
    assert restored_pipeline["graph"] == original_graph

    # Verify GET /api/pipelines/{pid} reflects restored state
    get_res = client.get(f"/api/pipelines/{pid}")
    assert get_res.status_code == 200
    assert get_res.json()["pipeline"]["graph"] == original_graph