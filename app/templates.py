"""Phase 7: Pipeline Templates Library & One-Click Blueprint Cloning."""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException

from app.db import get_conn, init_db, row_to_pipeline, utc_now

router = APIRouter(tags=["templates"])

TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "etl",
        "name": "ETL Data Lakehouse",
        "description": "Batch & streaming ingestion into Iceberg lakehouse with schema quality gates.",
        "graph": {
            "nodes": [
                {"id": "etl_1", "label": "Kafka CDC Source", "type": "source", "x": 60, "y": 140, "latency_ms": 20},
                {"id": "etl_2", "label": "PII Redact Filter", "type": "filter", "x": 280, "y": 140, "latency_ms": 15},
                {"id": "etl_3", "label": "Parquet Transform", "type": "transform", "x": 500, "y": 140, "latency_ms": 45},
                {"id": "etl_4", "label": "Iceberg Sink", "type": "sink", "x": 720, "y": 140, "latency_ms": 22},
            ],
            "edges": [
                {"id": "e1", "source": "etl_1", "target": "etl_2"},
                {"id": "e2", "source": "etl_2", "target": "etl_3"},
                {"id": "e3", "source": "etl_3", "target": "etl_4"},
            ],
        },
    },
    {
        "id": "ml-fanout",
        "name": "ML Inference Fan-Out",
        "description": "Feature hydration fanned out across parallel scoring and ranking models.",
        "graph": {
            "nodes": [
                {"id": "ml_1", "label": "Feature Store", "type": "source", "x": 60, "y": 160, "latency_ms": 14},
                {"id": "ml_2", "label": "Fraud Model", "type": "transform", "x": 320, "y": 80, "latency_ms": 38},
                {"id": "ml_3", "label": "Ranker Model", "type": "transform", "x": 320, "y": 240, "latency_ms": 32},
                {"id": "ml_4", "label": "Decision Sink", "type": "sink", "x": 620, "y": 160, "latency_ms": 12},
            ],
            "edges": [
                {"id": "e1", "source": "ml_1", "target": "ml_2"},
                {"id": "e2", "source": "ml_1", "target": "ml_3"},
                {"id": "e3", "source": "ml_2", "target": "ml_4"},
                {"id": "e4", "source": "ml_3", "target": "ml_4"},
            ],
        },
    },
    {
        "id": "incident-remediation",
        "name": "Incident Auto-Remediation",
        "description": "Alert triage, blast-radius filter, automated runbook execution, and PagerDuty sync.",
        "graph": {
            "nodes": [
                {"id": "inc_1", "label": "Alert Webhook", "type": "source", "x": 60, "y": 140, "latency_ms": 10},
                {"id": "inc_2", "label": "Severity Filter", "type": "filter", "x": 280, "y": 140, "latency_ms": 12},
                {"id": "inc_3", "label": "Runbook Executor", "type": "transform", "x": 500, "y": 140, "latency_ms": 60},
                {"id": "inc_4", "label": "Audit Dispatch", "type": "sink", "x": 720, "y": 140, "latency_ms": 18},
            ],
            "edges": [
                {"id": "e1", "source": "inc_1", "target": "inc_2"},
                {"id": "e2", "source": "inc_2", "target": "inc_3"},
                {"id": "e3", "source": "inc_3", "target": "inc_4"},
            ],
        },
    },
]

_TEMPLATE_BY_ID = {t["id"]: t for t in TEMPLATES}


@router.get("/api/templates")
def list_templates() -> dict[str, Any]:
    return {
        "templates": [
            {
                "id": t["id"],
                "name": t["name"],
                "description": t["description"],
                "node_count": len(t["graph"]["nodes"]),
                "edge_count": len(t["graph"]["edges"]),
            }
            for t in TEMPLATES
        ]
    }


@router.post("/api/templates/{template_id}/instantiate", status_code=201)
def instantiate_template(template_id: str) -> dict[str, Any]:
    tpl = _TEMPLATE_BY_ID.get(template_id)
    if not tpl:
        raise HTTPException(status_code=404, detail=f"Template '{template_id}' not found")
    init_db()
    now = utc_now()
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO pipelines (name, description, graph_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (tpl["name"], tpl["description"], json.dumps(tpl["graph"]), now, now),
        )
        pid = cur.lastrowid
        conn.execute(
            "INSERT INTO telemetry_events (pipeline_id, level, message, metric_val, created_at) VALUES (?, ?, ?, ?, ?)",
            (pid, "INFO", f"Instantiated from template '{tpl['name']}'", 0.0, now),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM pipelines WHERE id = ?", (pid,)).fetchone()
        return {"pipeline": row_to_pipeline(row), "template_id": template_id}
    finally:
        conn.close()
