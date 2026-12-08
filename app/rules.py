"""Phase 5: Automation Rules Engine (safe expression evaluator & trigger actions)."""
from __future__ import annotations

import json
import re
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import get_conn, init_db, utc_now

router = APIRouter(tags=["rules"])

_COND_RE = re.compile(
    r"^\s*(latency_ms|error_rate|node_count|edge_count|status)\s*(>=|<=|==|!=|>|<)\s*(['\"]?[A-Za-z0-9_.\-]+['\"]?)\s*$"
)
_VALID_ACTIONS = {"notify", "retry", "halt"}


class RuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    condition_expr: str = Field(..., min_length=3, max_length=160)
    action_type: str = Field(default="notify")


def evaluate_condition(expr: str, metrics: dict[str, Any]) -> bool:
    """Safely evaluate a rule condition expression without eval()."""
    m = _COND_RE.match(str(expr or ""))
    if not m:
        raise ValueError(f"Unsupported condition expression: {expr!r}")
    field, op, raw_val = m.group(1), m.group(2), m.group(3).strip()
    actual = metrics.get(field)
    if field == "status":
        target = raw_val.strip("'\"")
        actual_s = str(actual or "").strip().lower()
        target_s = target.lower()
        if op == "==":
            return actual_s == target_s
        if op == "!=":
            return actual_s != target_s
        raise ValueError(f"Operator {op!r} is not valid for string field 'status'")

    target_num = float(raw_val.strip("'\""))
    actual_num = float(actual if actual is not None else 0.0)
    if op == ">":
        return actual_num > target_num
    if op == ">=":
        return actual_num >= target_num
    if op == "<":
        return actual_num < target_num
    if op == "<=":
        return actual_num <= target_num
    if op == "==":
        return actual_num == target_num
    if op == "!=":
        return actual_num != target_num
    return False


def _row_to_rule(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "pipeline_id": row["pipeline_id"],
        "name": row["name"],
        "condition_expr": row["condition_expr"],
        "action_type": row["action_type"],
        "enabled": bool(row["enabled"]),
        "created_at": row["created_at"],
    }


@router.get("/api/pipelines/{pid}/rules")
def list_rules(pid: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        p = conn.execute("SELECT id FROM pipelines WHERE id = ?", (pid,)).fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        rows = conn.execute("SELECT * FROM rules WHERE pipeline_id = ? ORDER BY id ASC", (pid,)).fetchall()
        return {"rules": [_row_to_rule(r) for r in rows]}
    finally:
        conn.close()


@router.post("/api/pipelines/{pid}/rules", status_code=201)
def create_rule(pid: int, payload: RuleCreate) -> dict[str, Any]:
    init_db()
    action = payload.action_type.strip().lower()
    if action not in _VALID_ACTIONS:
        raise HTTPException(status_code=400, detail=f"Invalid action_type: {action}")
    if not _COND_RE.match(payload.condition_expr.strip()):
        raise HTTPException(status_code=400, detail="Invalid condition_expr syntax")
    conn = get_conn()
    try:
        p = conn.execute("SELECT id FROM pipelines WHERE id = ?", (pid,)).fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        now = utc_now()
        cur = conn.execute(
            "INSERT INTO rules (pipeline_id, name, condition_expr, action_type, enabled, created_at) VALUES (?, ?, ?, ?, 1, ?)",
            (pid, payload.name.strip(), payload.condition_expr.strip(), action, now),
        )
        rid = cur.lastrowid
        conn.commit()
        row = conn.execute("SELECT * FROM rules WHERE id = ?", (rid,)).fetchone()
        return {"rule": _row_to_rule(row)}
    finally:
        conn.close()


@router.patch("/api/rules/{rid}/toggle")
def toggle_rule(rid: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM rules WHERE id = ?", (rid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Rule not found")
        new_val = 0 if row["enabled"] else 1
        conn.execute("UPDATE rules SET enabled = ? WHERE id = ?", (new_val, rid))
        conn.commit()
        updated = conn.execute("SELECT * FROM rules WHERE id = ?", (rid,)).fetchone()
        return {"rule": _row_to_rule(updated)}
    finally:
        conn.close()


@router.delete("/api/rules/{rid}")
def delete_rule(rid: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM rules WHERE id = ?", (rid,))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Rule not found")
        return {"deleted": True, "id": rid}
    finally:
        conn.close()


@router.post("/api/pipelines/{pid}/rules/evaluate")
def evaluate_pipeline_rules(pid: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        p = conn.execute("SELECT * FROM pipelines WHERE id = ?", (pid,)).fetchone()
        if not p:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        graph = json.loads(p["graph_json"])
        nodes = graph.get("nodes") or []
        edges = graph.get("edges") or []
        last_run = conn.execute(
            "SELECT * FROM pipeline_runs WHERE pipeline_id = ? ORDER BY id DESC LIMIT 1", (pid,)
        ).fetchone()
        total_latency = int(last_run["duration_ms"]) if last_run else sum(int(n.get("latency_ms", 20)) for n in nodes)
        run_status = str(last_run["status"]) if last_run else "completed"
        metrics = {
            "latency_ms": float(total_latency),
            "error_rate": 0.0 if run_status.lower() == "completed" else 1.0,
            "node_count": float(len(nodes)),
            "edge_count": float(len(edges)),
            "status": run_status.lower(),
        }
        rows = conn.execute(
            "SELECT * FROM rules WHERE pipeline_id = ? AND enabled = 1 ORDER BY id ASC", (pid,)
        ).fetchall()
        triggered: list[dict[str, Any]] = []
        now = utc_now()
        for r in rows:
            try:
                matched = evaluate_condition(r["condition_expr"], metrics)
            except ValueError:
                matched = False
            if matched:
                lvl = "ERROR" if r["action_type"] == "halt" else ("WARN" if r["action_type"] == "retry" else "INFO")
                msg = f"Rule '{r['name']}' triggered ({r['condition_expr']}) -> action={r['action_type']}"
                conn.execute(
                    "INSERT INTO telemetry_events (pipeline_id, level, message, metric_val, created_at) VALUES (?, ?, ?, ?, ?)",
                    (pid, lvl, msg, float(metrics["latency_ms"]), now),
                )
                triggered.append({
                    "rule_id": r["id"],
                    "name": r["name"],
                    "condition_expr": r["condition_expr"],
                    "action_type": r["action_type"],
                    "message": msg,
                })
        conn.commit()
        return {
            "pipeline_id": pid,
            "metrics": metrics,
            "evaluated": len(rows),
            "triggered_count": len(triggered),
            "triggered": triggered,
        }
    finally:
        conn.close()
