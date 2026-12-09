"""FastAPI application entrypoint for PulseBoard Studio."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager

from app.dag_engine import execute_dag, validate_dag
from app.db import DEFAULT_GRAPH, get_conn, init_db, row_to_pipeline, utc_now
from app.models import PipelineCreate, PipelineUpdate
from app.rules import router as rules_router
from app.snapshots import router as snapshots_router
from app.telemetry import router as telemetry_router
from app.templates import router as templates_router
from app.io_bundle import router as io_bundle_router

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(title="PulseBoard Studio", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

app.include_router(snapshots_router)
app.include_router(rules_router)
app.include_router(telemetry_router)
app.include_router(templates_router)
app.include_router(io_bundle_router)


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/health")
def health() -> dict[str, Any]:
    mode = init_db()
    return {"status": "ok", "app": "PulseBoard Studio", "db_mode": mode}


@app.get("/api/system/summary")
def get_system_summary() -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        pipelines_count = conn.execute("SELECT COUNT(*) FROM pipelines").fetchone()[0]
        
        # Calculate total nodes across all pipelines
        pipelines_rows = conn.execute("SELECT graph_json FROM pipelines").fetchall()
        total_nodes = 0
        for row in pipelines_rows:
            try:
                g = json.loads(row["graph_json"])
                nodes = g.get("nodes", [])
                if isinstance(nodes, list):
                    total_nodes += len(nodes)
            except Exception:
                pass

        runs_count = conn.execute("SELECT COUNT(*) FROM pipeline_runs").fetchone()[0]
        rules_count = conn.execute("SELECT COUNT(*) FROM rules").fetchone()[0]
        telemetry_count = conn.execute("SELECT COUNT(*) FROM telemetry_events").fetchone()[0]

        return {
            "pipelines": int(pipelines_count),
            "total_nodes": int(total_nodes),
            "runs": int(runs_count),
            "rules": int(rules_count),
            "telemetry_events": int(telemetry_count),
        }
    finally:
        conn.close()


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


@app.post("/api/pipelines/{pid}/validate")
def validate_pipeline(pid: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM pipelines WHERE id = ?", (pid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        graph = json.loads(row["graph_json"])
        return validate_dag(graph)
    finally:
        conn.close()


@app.post("/api/pipelines/{pid}/execute")
def execute_pipeline(pid: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM pipelines WHERE id = ?", (pid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        graph = json.loads(row["graph_json"])
        res = execute_dag(graph)
        if res["status"] != "completed":
            raise HTTPException(status_code=400, detail=res.get("error", "Invalid DAG"))
        now = utc_now()
        cur = conn.execute(
            "INSERT INTO pipeline_runs (pipeline_id, status, duration_ms, steps_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (pid, res["status"], int(res["duration_ms"]), json.dumps(res["steps"]), now),
        )
        run_id = cur.lastrowid
        conn.execute(
            "INSERT INTO telemetry_events (pipeline_id, level, message, metric_val, created_at) VALUES (?, ?, ?, ?, ?)",
            (pid, "INFO", f"Run #{run_id} completed {len(res['steps'])} steps in {res['duration_ms']}ms", float(res["duration_ms"]), now),
        )
        conn.commit()
        return {"run_id": run_id, "pipeline_id": pid, "status": res["status"], "duration_ms": res["duration_ms"], "steps": res["steps"], "created_at": now}
    finally:
        conn.close()


@app.get("/api/pipelines/{pid}/runs")
def list_pipeline_runs(pid: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM pipeline_runs WHERE pipeline_id = ? ORDER BY id DESC LIMIT 30", (pid,)).fetchall()
        runs = [
            {
                "id": r["id"],
                "pipeline_id": r["pipeline_id"],
                "status": r["status"],
                "duration_ms": r["duration_ms"],
                "steps": json.loads(r["steps_json"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
        return {"runs": runs}
    finally:
        conn.close()


@app.get("/api/pipelines/{pid}/stats")
def get_pipeline_stats(pid: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM pipelines WHERE id = ?", (pid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        graph = json.loads(row["graph_json"])
        nodes = graph.get("nodes") or []
        edges = graph.get("edges") or []
        rule_count = conn.execute("SELECT COUNT(*) FROM rules WHERE pipeline_id = ?", (pid,)).fetchone()[0]
        runs = conn.execute("SELECT status, duration_ms FROM pipeline_runs WHERE pipeline_id = ?", (pid,)).fetchall()
        run_count = len(runs)
        avg_duration = round(sum(float(r["duration_ms"]) for r in runs) / run_count, 2) if run_count else 0.0
        passed_runs = sum(1 for r in runs if str(r["status"]).lower() == "completed")
        pass_rate = round((passed_runs / run_count) * 100.0, 2) if run_count else 100.0
        return {
            "pipeline_id": pid,
            "node_count": len(nodes),
            "edge_count": len(edges),
            "rule_count": int(rule_count),
            "run_count": run_count,
            "avg_duration_ms": avg_duration,
            "pass_rate": pass_rate,
        }
    finally:
        conn.close()