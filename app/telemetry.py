"""Telemetry endpoints and router for PulseBoard Studio."""
from __future__ import annotations

from typing import Any
from fastapi import APIRouter, HTTPException, Query
from app.db import get_conn, init_db, utc_now

router = APIRouter(tags=["telemetry"])


@router.get("/api/pipelines/{pid}/telemetry")
def get_telemetry(pid: int, level: str = Query("ALL", pattern="^(ALL|INFO|WARN|ERROR)$")) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT id FROM pipelines WHERE id = ?", (pid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        
        if level == "ALL":
            rows = conn.execute(
                "SELECT * FROM telemetry_events WHERE pipeline_id = ? ORDER BY id DESC LIMIT 50",
                (pid,),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM telemetry_events WHERE pipeline_id = ? AND level = ? ORDER BY id DESC LIMIT 50",
                (pid, level),
            ).fetchall()

        events = [
            {
                "id": r["id"],
                "pipeline_id": r["pipeline_id"],
                "level": r["level"],
                "message": r["message"],
                "metric_val": r["metric_val"],
                "created_at": r["created_at"],
            }
            for r in rows
        ]
        return {"events": events}
    finally:
        conn.close()


@router.post("/api/pipelines/{pid}/telemetry/emit", status_code=201)
def emit_telemetry(pid: int, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT id FROM pipelines WHERE id = ?", (pid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        
        data = payload or {}
        level = data.get("level", "INFO")
        if level not in ("INFO", "WARN", "ERROR"):
            level = "INFO"
        message = data.get("message", "Synthetic telemetry pulse emitted")
        metric_val = float(data.get("metric_val", 42.0))
        now = utc_now()

        cur = conn.execute(
            "INSERT INTO telemetry_events (pipeline_id, level, message, metric_val, created_at) VALUES (?, ?, ?, ?, ?)",
            (pid, level, message, metric_val, now),
        )
        eid = cur.lastrowid
        conn.commit()

        event = {
            "id": eid,
            "pipeline_id": pid,
            "level": level,
            "message": message,
            "metric_val": metric_val,
            "created_at": now,
        }
        return {"event": event}
    finally:
        conn.close()


@router.delete("/api/pipelines/{pid}/telemetry", status_code=204)
def clear_telemetry(pid: int) -> None:
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT id FROM pipelines WHERE id = ?", (pid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        
        conn.execute("DELETE FROM telemetry_events WHERE pipeline_id = ?", (pid,))
        conn.commit()
        return None
    finally:
        conn.close()