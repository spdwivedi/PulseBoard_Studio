"""SQLite WAL persistence layer for PulseBoard Studio."""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "pulseboard.db"


def get_db_path() -> Path:
    env_path = os.environ.get("PULSEBOARD_DB_PATH", "").strip()
    p = Path(env_path) if env_path else DEFAULT_DB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(get_db_path()), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


DEFAULT_GRAPH = {
    "nodes": [
        {"id": "n1", "label": "Order Ingest", "type": "source", "x": 60, "y": 130, "latency_ms": 18},
        {"id": "n2", "label": "Schema Validate", "type": "filter", "x": 280, "y": 130, "latency_ms": 24},
        {"id": "n3", "label": "Risk Enrich", "type": "transform", "x": 500, "y": 130, "latency_ms": 42},
        {"id": "n4", "label": "Dispatch Queue", "type": "sink", "x": 720, "y": 130, "latency_ms": 15},
    ],
    "edges": [
        {"id": "e1", "source": "n1", "target": "n2"},
        {"id": "e2", "source": "n2", "target": "n3"},
        {"id": "e3", "source": "n3", "target": "n4"},
    ],
}


def init_db() -> str:
    conn = get_conn()
    try:
        mode = conn.execute("PRAGMA journal_mode=WAL;").fetchone()[0]
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS pipelines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                graph_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS pipeline_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pipeline_id INTEGER NOT NULL,
                status TEXT NOT NULL,
                duration_ms INTEGER NOT NULL DEFAULT 0,
                steps_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                FOREIGN KEY (pipeline_id) REFERENCES pipelines(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pipeline_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                condition_expr TEXT NOT NULL,
                action_type TEXT NOT NULL DEFAULT 'notify',
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY (pipeline_id) REFERENCES pipelines(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS telemetry_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pipeline_id INTEGER NOT NULL,
                level TEXT NOT NULL DEFAULT 'INFO',
                message TEXT NOT NULL,
                metric_val REAL NOT NULL DEFAULT 0.0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (pipeline_id) REFERENCES pipelines(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pipeline_id INTEGER NOT NULL,
                label TEXT NOT NULL DEFAULT 'Checkpoint',
                graph_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (pipeline_id) REFERENCES pipelines(id) ON DELETE CASCADE
            );
            """
        )
        cnt = conn.execute("SELECT COUNT(*) FROM pipelines").fetchone()[0]
        if cnt == 0:
            now = utc_now()
            cur = conn.execute(
                "INSERT INTO pipelines (name, description, graph_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (
                    "Order Fulfillment DAG",
                    "Default production workflow for order ingestion, validation, risk enrichment, and dispatch.",
                    json.dumps(DEFAULT_GRAPH),
                    now,
                    now,
                ),
            )
            pid = cur.lastrowid
            conn.execute(
                "INSERT INTO telemetry_events (pipeline_id, level, message, metric_val, created_at) VALUES (?, ?, ?, ?, ?)",
                (pid, "INFO", "Pipeline initialized and ready for execution", 18.5, now),
            )
        conn.commit()
        return str(mode).lower()
    finally:
        conn.close()


def row_to_pipeline(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "graph": json.loads(row["graph_json"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
