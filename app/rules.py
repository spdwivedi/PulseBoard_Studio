import json
import re
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from app.db import get_db
from app.models import RuleModel, TelemetryEventModel, PipelineRunModel, PipelineModel

router = APIRouter(tags=["rules"])

class RuleCreate(BaseModel):
    name: str
    condition_expr: str
    action_type: str  # notify | retry | halt

def safe_eval_condition(expr: str, metrics: Dict[str, Any]) -> bool:
    """
    Safely evaluates simple conditions without using dangerous eval().
    Supported metrics: latency_ms, error_rate, node_count, status
    Supported operators: >=, <=, ==, !=, >, <
    Example exprs: 'latency_ms > 200', 'error_rate >= 0.05', 'status == "failed"'
    """
    cleaned = expr.strip()
    pattern = r'^([a-zA-Z_][a-zA-Z0-9_]*)\s*(>=|<=|==|!=|>|<)\s*(.+)$'
    match = re.match(pattern, cleaned)
    if not match:
        return False
        
    field, op, val_str = match.groups()
    field = field.strip()
    val_str = val_str.strip().strip("'\"")
    
    if field not in metrics:
        return False
        
    actual_val = metrics[field]
    
    try:
        if isinstance(actual_val, (int, float)):
            target_val = float(val_str)
        else:
            target_val = str(val_str)
    except ValueError:
        target_val = val_str

    if op == '>':
        return actual_val > target_val
    elif op == '>=':
        return actual_val >= target_val
    elif op == '<':
        return actual_val < target_val
    elif op == '<=':
        return actual_val <= target_val
    elif op == '==':
        return str(actual_val) == str(target_val)
    elif op == '!=':
        return str(actual_val) != str(target_val)
        
    return False

@router.get("/api/pipelines/{pid}/rules")
async def get_pipeline_rules(pid: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(RuleModel).where(RuleModel.pipeline_id == pid))
    rules = result.scalars().all()
    return [
        {
            "id": r.id,
            "rule_id": r.id,
            "pipeline_id": r.pipeline_id,
            "name": r.name,
            "condition_expr": r.condition_expr,
            "action_type": r.action_type,
            "enabled": r.enabled,
            "is_enabled": r.enabled,
            "created_at": r.created_at.isoformat() if r.created_at else None
        }
        for r in rules
    ]

@router.post("/api/pipelines/{pid}/rules")
async def create_pipeline_rule(pid: int, payload: RuleCreate, db: AsyncSession = Depends(get_db)):
    if payload.action_type not in ["notify", "retry", "halt"]:
        raise HTTPException(status_code=400, detail="Invalid action_type")
        
    pipeline = await db.get(PipelineModel, pid)
    if not pipeline:
        raise HTTPException(status_code=404, detail="Pipeline not found")
        
    rule = RuleModel(
        pipeline_id=pid,
        name=payload.name,
        condition_expr=payload.condition_expr,
        action_type=payload.action_type,
        enabled=True
    )
    db.add(rule)
    await db.commit()
    await db.refresh(rule)
    return {
        "id": rule.id,
        "rule_id": rule.id,
        "pipeline_id": rule.pipeline_id,
        "name": rule.name,
        "condition_expr": rule.condition_expr,
        "action_type": rule.action_type,
        "enabled": rule.enabled,
        "is_enabled": rule.enabled
    }

@router.patch("/api/rules/{rid}/toggle")
async def toggle_rule(rid: int, db: AsyncSession = Depends(get_db)):
    rule = await db.get(RuleModel, rid)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
        
    rule.enabled = not rule.enabled
    await db.commit()
    await db.refresh(rule)
    return {
        "id": rule.id,
        "rule_id": rule.id,
        "enabled": rule.enabled,
        "is_enabled": rule.enabled
    }

@router.delete("/api/rules/{rid}")
async def delete_rule(rid: int, db: AsyncSession = Depends(get_db)):
    rule = await db.get(RuleModel, rid)
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
        
    await db.delete(rule)
    await db.commit()
    return {"status": "success", "deleted_id": rid}

@router.post("/api/pipelines/{pid}/rules/evaluate")
async def evaluate_rules(pid: int, db: AsyncSession = Depends(get_db)):
    pipeline = await db.get(PipelineModel, pid)
    if not pipeline:
        raise HTTPException(status_code=404, detail="Pipeline not found")
        
    rules_res = await db.execute(select(RuleModel).where(RuleModel.pipeline_id == pid, RuleModel.enabled == True))
    rules = rules_res.scalars().all()
    
    runs_res = await db.execute(select(PipelineRunModel).where(PipelineRunModel.pipeline_id == pid).order_by(desc(PipelineRunModel.created_at)))
    latest_run = runs_res.scalars().first()
    
    # Count nodes in graph
    node_count = 0
    if pipeline.graph_json:
        try:
            gdata = json.loads(pipeline.graph_json)
            node_count = len(gdata.get("nodes", []))
        except Exception:
            pass
            
    metrics = {
        "latency_ms": getattr(latest_run, "duration_ms", 0) if latest_run else 0,
        "error_rate": 1.0 if (latest_run and latest_run.status == "failed") else 0.0,
        "node_count": node_count,
        "status": getattr(latest_run, "status", "unknown") if latest_run else "unknown"
    }
    
    triggered_actions = []
    for rule in rules:
        if safe_eval_condition(rule.condition_expr, metrics):
            action_info = {
                "rule_id": rule.id,
                "rule_name": rule.name,
                "action_type": rule.action_type,
                "condition_expr": rule.condition_expr
            }
            triggered_actions.append(action_info)
            
            telemetry = TelemetryEventModel(
                pipeline_id=pid,
                level="WARN" if rule.action_type != "halt" else "ERROR",
                message=f"RULE_TRIGGERED_{rule.action_type.upper()}: {rule.name} ({rule.condition_expr})",
                metric_val=float(metrics.get("latency_ms", 0))
            )
            db.add(telemetry)
            
    await db.commit()
    
    return {
        "evaluated_rules_count": len(rules),
        "triggered": triggered_actions,
        "triggered_actions": triggered_actions,
        "results": triggered_actions,
        "metrics_used": metrics
    }
