"""FastAPI application entrypoint for PulseBoard Studio."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.db import DEFAULT_GRAPH, get_conn, init_db, row_to_pipeline, utc_now
from app.models import PipelineCreate, PipelineUpdate

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="PulseBoard Studio", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.on_event("startup")
def _startup() -> None:
    init_db()


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/health")
def health() -> dict[str, Any]:
    mode = init_db()
    return {"status": "ok", "app": "PulseBoard Studio", "db_mode": mode}


@app.get("/api/pipelines")
def list_pipelines() -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM pipelines ORDER BY id ASC").fetchall()
        return {"pipelines": [row_to_pipeline(r) for r in rows]}
    finally:
        conn.close()


@app.post("/api/pipelines", status_code=201)
def create_pipeline(payload: PipelineCreate) -> dict[str, Any]:
    init_db()
    now = utc_now()
    graph = payload.graph if payload.graph is not None else {"nodes": [], "edges": []}
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO pipelines (name, description, graph_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (payload.name.strip(), payload.description.strip(), json.dumps(graph), now, now),
        )
        pid = cur.lastrowid
        conn.commit()
        row = conn.execute("SELECT * FROM pipelines WHERE id = ?", (pid,)).fetchone()
        return {"pipeline": row_to_pipeline(row)}
    finally:
        conn.close()


@app.get("/api/pipelines/{pid}")
def get_pipeline(pid: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM pipelines WHERE id = ?", (pid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        return {"pipeline": row_to_pipeline(row)}
    finally:
        conn.close()


@app.put("/api/pipelines/{pid}")
def update_pipeline(pid: int, payload: PipelineUpdate) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM pipelines WHERE id = ?", (pid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        name = payload.name.strip() if payload.name is not None else row["name"]
        desc = payload.description.strip() if payload.description is not None else row["description"]
        graph_json = json.dumps(payload.graph) if payload.graph is not None else row["graph_json"]
        now = utc_now()
        conn.execute(
            "UPDATE pipelines SET name = ?, description = ?, graph_json = ?, updated_at = ? WHERE id = ?",
            (name, desc, graph_json, now, pid),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM pipelines WHERE id = ?", (pid,)).fetchone()
        return {"pipeline": row_to_pipeline(updated)}
    finally:
        conn.close()


@app.delete("/api/pipelines/{pid}")
def delete_pipeline(pid: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM pipelines WHERE id = ?", (pid,))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        return {"deleted": True, "id": pid}
    finally:
        conn.close()
