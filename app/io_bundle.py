import json
import hashlib
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, field_validator

from app.db import get_conn, row_to_pipeline, utc_now

router = APIRouter(prefix="/api/pipelines", tags=["io_bundle"])

class PipelineExportResponse(BaseModel):
    version: str = "1.0"
    pipeline: Dict[str, Any]
    rules: List[Dict[str, Any]]
    checksum: str

class PipelineImportNode(BaseModel):
    id: str
    type: str
    position: Optional[Dict[str, float]] = None
    data: Optional[Dict[str, Any]] = None

class PipelineImportEdge(BaseModel):
    id: str
    source: str
    target: str

class PipelineImportGraph(BaseModel):
    nodes: List[PipelineImportNode] = Field(default_factory=list)
    edges: List[PipelineImportEdge] = Field(default_factory=list)

class PipelineImportPayload(BaseModel):
    version: Optional[str] = "1.0"
    pipeline: Dict[str, Any]
    rules: Optional[List[Dict[str, Any]]] = Field(default_factory=list)
    checksum: Optional[str] = None

    @field_validator('pipeline')
    @classmethod
    def validate_pipeline(cls, v: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(v, dict):
            raise ValueError("Pipeline must be a dictionary")
        if not v.get("name") or not isinstance(v.get("name"), str):
            raise ValueError("Pipeline must have a valid string 'name'")
        
        # graph_json validation
        graph = v.get("graph") if v.get("graph") is not None else v.get("graph_json")
        if graph is not None:
            if isinstance(graph, str):
                try:
                    graph = json.loads(graph)
                except Exception:
                    raise ValueError("graph data is not valid JSON")
            if not isinstance(graph, dict):
                raise ValueError("graph must be a dictionary or JSON string")
            if "nodes" not in graph or not isinstance(graph["nodes"], list):
                raise ValueError("Graph must contain a 'nodes' list")
            if "edges" not in graph or not isinstance(graph["edges"], list):
                raise ValueError("Graph must contain an 'edges' list")
        else:
            raise ValueError("Pipeline must contain 'graph' or 'graph_json'")
        return v

@router.get("/{pid}/export", response_model=PipelineExportResponse)
def export_pipeline(pid: int):
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, name, description, graph_json, created_at, updated_at FROM pipelines WHERE id = ?", (pid,))
        row = cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Pipeline not found")
        
        pipeline_dict = row_to_pipeline(row)
        
        cur.execute("SELECT id, pipeline_id, name, condition_expr, action_type, enabled, created_at FROM rules WHERE pipeline_id = ?", (pid,))
        rule_rows = cur.fetchall()
        rules_list = []
        for r in rule_rows:
            rules_list.append({
                "id": r[0],
                "pipeline_id": r[1],
                "name": r[2],
                "condition_expr": r[3],
                "action_type": r[4],
                "enabled": bool(r[5]),
                "created_at": r[6]
            })
            
        graph = pipeline_dict.get("graph") if pipeline_dict.get("graph") is not None else pipeline_dict.get("graph_json")
        canonical_data = {
            "pipeline": {
                "name": pipeline_dict.get("name"),
                "description": pipeline_dict.get("description"),
                "graph": graph
            },
            "rules": [{
                "name": ru["name"],
                "condition_expr": ru["condition_expr"],
                "action_type": ru["action_type"],
                "enabled": ru["enabled"]
            } for ru in rules_list]
        }
        canonical_str = json.dumps(canonical_data, sort_keys=True)
        checksum = hashlib.sha256(canonical_str.encode("utf-8")).hexdigest()
        
        return {
            "version": "1.0",
            "pipeline": pipeline_dict,
            "rules": rules_list,
            "checksum": checksum
        }
    finally:
        conn.close()

@router.import_route if hasattr(router, "import_route") else router.post("/import", status_code=status.HTTP_201_CREATED)
def import_pipeline(payload: PipelineImportPayload):
    p_data = payload.pipeline
    name = p_data.get("name")
    description = p_data.get("description", "")
    graph = p_data.get("graph") if p_data.get("graph") is not None else p_data.get("graph_json")
    graph_json_str = json.dumps(graph) if isinstance(graph, dict) else str(graph)
    
    # Optional checksum validation if provided
    if payload.checksum:
        canonical_data = {
            "pipeline": {
                "name": name,
                "description": description,
                "graph": graph
            },
            "rules": [{
                "name": ru.get("name"),
                "condition_expr": ru.get("condition_expr"),
                "action_type": ru.get("action_type"),
                "enabled": bool(ru.get("enabled"))
            } for ru in (payload.rules or [])]
        }
        canonical_str = json.dumps(canonical_data, sort_keys=True)
        expected_checksum = hashlib.sha256(canonical_str.encode("utf-8")).hexdigest()
        if expected_checksum != payload.checksum:
            raise HTTPException(status_code=400, detail="Checksum mismatch: payload integrity verification failed")

    now = utc_now()
    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO pipelines (name, description, graph_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (name, description, graph_json_str, now, now)
        )
        new_pid = cur.lastrowid
        
        imported_rules_count = 0
        if payload.rules:
            for ru in payload.rules:
                r_name = ru.get("name", "Imported Rule")
                r_cond = ru.get("condition_expr", "true")
                r_act = ru.get("action_type", "log")
                r_enabled = 1 if ru.get("enabled", True) else 0
                cur.execute(
                    "INSERT INTO rules (pipeline_id, name, condition_expr, action_type, enabled, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (new_pid, r_name, r_cond, r_act, r_enabled, now)
                )
                imported_rules_count += 1
                
        conn.commit()
        
        cur.execute("SELECT id, name, description, graph_json, created_at, updated_at FROM pipelines WHERE id = ?", (new_pid,))
        new_row = cur.fetchone()
        created_pipeline = row_to_pipeline(new_row)
        
        return {
            "pipeline": created_pipeline,
            "imported_rules": imported_rules_count
        }
    except Exception as e:
        conn.rollback()
        if isinstance(e, HTTPException):
            raise e
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        conn.close()