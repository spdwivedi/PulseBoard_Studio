"""FastAPI APIRouter for Phase 4 snapshots & graph history checkpoints."""
from __future__ import annotations

import json
from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import get_conn, row_to_pipeline, utc_now

router = APIRouter(prefix="/api/pipelines", tags=["snapshots"])


def _ensure_snapshots_table() -> None:
    conn = get_conn()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pipeline_id INTEGER NOT NULL,
                label TEXT NOT NULL DEFAULT 'Checkpoint',
                nodes_json TEXT NOT NULL DEFAULT '[]',
                edges_json TEXT NOT NULL DEFAULT '[]',
                graph_json TEXT DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY (pipeline_id) REFERENCES pipelines(id) ON DELETE CASCADE
            );
            """
        )
        cursor = conn.execute("PRAGMA table_info(snapshots);")
        cols = {row["name"] for row in cursor.fetchall()}
        if "nodes_json" not in cols:
            conn.execute("ALTER TABLE snapshots ADD COLUMN nodes_json TEXT NOT NULL DEFAULT '[]';")
        if "edges_json" not in cols:
            conn.execute("ALTER TABLE snapshots ADD COLUMN edges_json TEXT NOT NULL DEFAULT '[]';")
        conn.commit()
    finally:
        conn.close()


class SnapshotCreate(BaseModel):
    label: str = Field(default="Checkpoint", max_length=120)
    nodes: Optional[list[dict[str, Any]]] = None
    edges: Optional[list[dict[str, Any]]] = None
    graph: Optional[dict[str, Any]] = None


class SnapshotRestore(BaseModel):
    snapshot_id: Optional[int] = None


@router.post("/{pid}/snapshots", status_code=201)
def create_snapshot(pid: int, payload: Optional[SnapshotCreate] = None) -> dict[str, Any]:
    _ensure_snapshots_table()
    conn = get_conn()
    try:
        p_row = conn.execute("SELECT * FROM pipelines WHERE id = ?", (pid,)).fetchone()
        if not p_row:
            raise HTTPException(status_code=404, detail="Pipeline not found")

        curr_graph = json.loads(p_row["graph_json"]) if p_row["graph_json"] else {"nodes": [], "edges": []}
        label = payload.label.strip() if payload and payload.label else "Checkpoint"

        if payload and payload.graph is not None:
            nodes = payload.graph.get("nodes", [])
            edges = payload.graph.get("edges", [])
        elif payload and (payload.nodes is not None or payload.edges is not None):
            nodes = payload.nodes or []
            edges = payload.edges or []
        else:
            nodes = curr_graph.get("nodes", [])
            edges = curr_graph.get("edges", [])

        graph_dict = {"nodes": nodes, "edges": edges}
        now = utc_now()

        cur = conn.execute(
            """
            INSERT INTO snapshots (pipeline_id, label, nodes_json, edges_json, graph_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (pid, label, json.dumps(nodes), json.dumps(edges), json.dumps(graph_dict), now),
        )
        conn.commit()
        snap_id = cur.lastrowid

        return {
            "id": snap_id,
            "pipeline_id": pid,
            "label": label,
            "nodes": nodes,
            "edges": edges,
            "graph": graph_dict,
            "created_at": now,
        }
    finally:
        conn.close()


@router.get("/{pid}/snapshots")
def list_snapshots(pid: int) -> dict[str, Any]:
    _ensure_snapshots_table()
    conn = get_conn()
    try:
        p_row = conn.execute("SELECT * FROM pipelines WHERE id = ?", (pid,)).fetchone()
        if not p_row:
            raise HTTPException(status_code=404, detail="Pipeline not found")

        rows = conn.execute(
            "SELECT * FROM snapshots WHERE pipeline_id = ? ORDER BY id DESC", (pid,)
        ).fetchall()

        snapshots = []
        for r in rows:
            nodes = json.loads(r["nodes_json"]) if r["nodes_json"] else []
            edges = json.loads(r["edges_json"]) if r["edges_json"] else []
            if not nodes and not edges and r["graph_json"]:
                g = json.loads(r["graph_json"])
                nodes = g.get("nodes", [])
                edges = g.get("edges", [])
            g_dict = {"nodes": nodes, "edges": edges}
            snapshots.append(
                {
                    "id": r["id"],
                    "pipeline_id": r["pipeline_id"],
                    "label": r["label"],
                    "nodes": nodes,
                    "edges": edges,
                    "graph": g_dict,
                    "created_at": r["created_at"],
                }
            )

        return {"snapshots": snapshots}
    finally:
        conn.close()


@router.post("/{pid}/snapshots/restore")
def restore_snapshot(pid: int, payload: Optional[SnapshotRestore] = None) -> dict[str, Any]:
    _ensure_snapshots_table()
    conn = get_conn()
    try:
        p_row = conn.execute("SELECT * FROM pipelines WHERE id = ?", (pid,)).fetchone()
        if not p_row:
            raise HTTPException(status_code=404, detail="Pipeline not found")

        snap_id = payload.snapshot_id if payload and payload.snapshot_id is not None else None
        if snap_id is not None:
            s_row = conn.execute(
                "SELECT * FROM snapshots WHERE id = ? AND pipeline_id = ?", (snap_id, pid)
            ).fetchone()
        else:
            s_row = conn.execute(
                "SELECT * FROM snapshots WHERE pipeline_id = ? ORDER BY id DESC LIMIT 1", (pid,)
            ).fetchone()

        if not s_row:
            raise HTTPException(status_code=404, detail="Snapshot not found")

        nodes = json.loads(s_row["nodes_json"]) if s_row["nodes_json"] else []
        edges = json.loads(s_row["edges_json"]) if s_row["edges_json"] else []
        if not nodes and not edges and s_row["graph_json"]:
            g = json.loads(s_row["graph_json"])
            nodes = g.get("nodes", [])
            edges = g.get("edges", [])

        restored_graph = {"nodes": nodes, "edges": edges}
        now = utc_now()

        conn.execute(
            "UPDATE pipelines SET graph_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(restored_graph), now, pid),
        )
        conn.commit()

        updated_p_row = conn.execute("SELECT * FROM pipelines WHERE id = ?", (pid,)).fetchone()
        pipeline_dict = row_to_pipeline(updated_p_row)
        return {"pipeline": pipeline_dict, "restored_snapshot_id": s_row["id"]}
    finally:
        conn.close()
