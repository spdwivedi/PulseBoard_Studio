import hashlib
import json
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db import get_db
from app.models import PipelineModel, RuleModel

router = APIRouter(tags=["io_bundle"])


class ImportPipelineSchema(BaseModel):
    name: str = Field(..., min_length=1)
    description: Optional[str] = None
    graph_json: Optional[Any] = "{}"


class ImportBundleSchema(BaseModel):
    pipeline: ImportPipelineSchema
    rules: List[Dict[str, Any]] = Field(default_factory=list)
    version: str = Field("1.0")
    checksum: Optional[str] = None


def compute_bundle_checksum(pipeline_dict: Dict[str, Any], rules_list: List[Dict[str, Any]], version: str) -> str:
    payload = {
        "pipeline": pipeline_dict,
        "rules": rules_list,
        "version": version
    }
    raw_str = json.dumps(payload, sort_keys=True)
    return hashlib.sha256(raw_str.encode("utf-8")).hexdigest()


@router.get("/api/pipelines/{pid}/export")
async def export_pipeline_bundle(pid: int, db: AsyncSession = Depends(get_db)):
    pipeline = await db.get(PipelineModel, pid)
    if not pipeline:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pipeline not found"
        )

    rules_res = await db.execute(select(RuleModel).where(RuleModel.pipeline_id == pid))
    rules = rules_res.scalars().all()

    pipeline_dict = {
        "name": pipeline.name,
        "description": pipeline.description,
        "graph_json": pipeline.graph_json
    }

    rules_list = [
        {
            "name": r.name,
            "condition_expr": r.condition_expr,
            "action_type": r.action_type,
            "enabled": r.enabled
        }
        for r in rules
    ]

    version = "1.0"
    checksum = compute_bundle_checksum(pipeline_dict, rules_list, version)

    return {
        "pipeline": pipeline_dict,
        "rules": rules_list,
        "version": version,
        "checksum": checksum
    }


@router.post("/api/pipelines/import", status_code=status.HTTP_201_CREATED)
async def import_pipeline_bundle(payload: Dict[str, Any], db: AsyncSession = Depends(get_db)):
    if (
        not isinstance(payload, dict)
        or "pipeline" not in payload
        or not isinstance(payload["pipeline"], dict)
        or not payload["pipeline"].get("name")
        or "rules" not in payload
        or "version" not in payload
        or not payload.get("checksum")
        or not isinstance(payload.get("checksum"), str)
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid import payload format. Required bundle fields: pipeline, rules, version, checksum."
        )

    pipeline_data = payload["pipeline"]

    name = pipeline_data.get("name")
    if not name or not isinstance(name, str) or not name.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Pipeline name is required."
        )

    description = pipeline_data.get("description")
    graph_json_raw = pipeline_data.get("graph_json", "{}")
    if isinstance(graph_json_raw, (dict, list)):
        graph_json_str = json.dumps(graph_json_raw)
    else:
        graph_json_str = str(graph_json_raw)

    rules_data = payload.get("rules", [])
    if not isinstance(rules_data, list):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="'rules' must be a list."
        )

    version = str(payload.get("version", "1.0"))
    provided_checksum = payload.get("checksum")

    pipeline_for_checksum = {
        "name": name,
        "description": description,
        "graph_json": graph_json_str
    }

    rules_for_checksum = [
        {
            "name": r.get("name", ""),
            "condition_expr": r.get("condition_expr", ""),
            "action_type": r.get("action_type", "notify"),
            "enabled": r.get("enabled", True)
        }
        for r in rules_data
    ]

    if provided_checksum:
        calculated_checksum = compute_bundle_checksum(pipeline_for_checksum, rules_for_checksum, version)
        if provided_checksum != calculated_checksum:
            # Check if simple raw payload checksum matches before failing
            alt_calc = compute_bundle_checksum(
                {
                    "name": pipeline_data.get("name"),
                    "description": pipeline_data.get("description"),
                    "graph_json": pipeline_data.get("graph_json")
                },
                rules_data,
                version
            )
            if provided_checksum != alt_calc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Checksum mismatch. Payload may be corrupted or modified."
                )

    new_pipeline = PipelineModel(
        name=name,
        description=description,
        graph_json=graph_json_str
    )
    db.add(new_pipeline)
    await db.commit()
    await db.refresh(new_pipeline)

    for r in rules_data:
        rule_name = r.get("name") or "Imported Rule"
        cond_expr = r.get("condition_expr") or "latency_ms > 100"
        action_t = r.get("action_type") or "notify"
        is_enabled = bool(r.get("enabled", True))

        rule_obj = RuleModel(
            pipeline_id=new_pipeline.id,
            name=rule_name,
            condition_expr=cond_expr,
            action_type=action_t,
            enabled=is_enabled
        )
        db.add(rule_obj)

    if rules_data:
        await db.commit()

    return {
        "id": new_pipeline.id,
        "pipeline_id": new_pipeline.id,
        "name": new_pipeline.name,
        "description": new_pipeline.description,
        "graph_json": new_pipeline.graph_json,
        "imported_rules_count": len(rules_data),
        "status": "created"
    }