import json
from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.models import PipelineModel

router = APIRouter(prefix="/api/templates", tags=["templates"])

BUILTIN_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "etl-lakehouse": {
        "id": "etl-lakehouse",
        "name": "ETL Data Lakehouse",
        "description": "Extract, transform, and load pipeline for raw data lake ingestion and warehouse sync.",
        "graph": {
            "nodes": [
                {"id": "extract_s3", "label": "S3 Raw Extractor", "type": "source", "latency": 15},
                {"id": "cleanse_parquet", "label": "Parquet Cleaning", "type": "process", "latency": 25},
                {"id": "transform_spark", "label": "Spark Aggregator", "type": "transform", "latency": 40},
                {"id": "load_snowflake", "label": "Snowflake Sink", "type": "sink", "latency": 20}
            ],
            "edges": [
                {"source": "extract_s3", "target": "cleanse_parquet"},
                {"source": "cleanse_parquet", "target": "transform_spark"},
                {"source": "transform_spark", "target": "load_snowflake"}
            ]
        }
    },
    "ml-inference": {
        "id": "ml-inference",
        "name": "ML Inference Fan-Out",
        "description": "High-throughput asynchronous ML model feature extraction and multi-model scoring.",
        "graph": {
            "nodes": [
                {"id": "req_gateway", "label": "API Gateway Ingest", "type": "source", "latency": 10},
                {"id": "feature_store", "label": "Feature Store Fetch", "type": "process", "latency": 15},
                {"id": "model_xgb", "label": "XGBoost Classifier", "type": "transform", "latency": 30},
                {"id": "model_llm", "label": "LLM Embeddings", "type": "transform", "latency": 50},
                {"id": "ensemble_agg", "label": "Ensemble Ranker", "type": "sink", "latency": 20}
            ],
            "edges": [
                {"source": "req_gateway", "target": "feature_store"},
                {"source": "feature_store", "target": "model_xgb"},
                {"source": "feature_store", "target": "model_llm"},
                {"source": "model_xgb", "target": "ensemble_agg"},
                {"source": "model_llm", "target": "ensemble_agg"}
            ]
        }
    },
    "incident-remediation": {
        "id": "incident-remediation",
        "name": "Incident Auto-Remediation",
        "description": "Automated alert triaging, health check probing, and service container restart trigger.",
        "graph": {
            "nodes": [
                {"id": "alert_webhook", "label": "PagerDuty Webhook", "type": "source", "latency": 5},
                {"id": "triage_eval", "label": "Rule Triage Engine", "type": "process", "latency": 10},
                {"id": "health_check", "label": "K8s Health Probe", "type": "process", "latency": 15},
                {"id": "restart_pod", "label": "Pod Restart Trigger", "type": "sink", "latency": 25}
            ],
            "edges": [
                {"source": "alert_webhook", "target": "triage_eval"},
                {"source": "triage_eval", "target": "health_check"},
                {"source": "health_check", "target": "restart_pod"}
            ]
        }
    }
}

@router.get("", response_model=List[Dict[str, Any]])
@router.get("/", response_model=List[Dict[str, Any]])
async def list_templates():
    """List all available built-in pipeline templates."""
    return list(BUILTIN_TEMPLATES.values())

@router.post("/{template_id}/instantiate", status_code=status.HTTP_201_CREATED)
async def instantiate_template(template_id: str, db: AsyncSession = Depends(get_db)):
    """Clone a pipeline blueprint from template_id and instantiate it as a new Pipeline."""
    template = BUILTIN_TEMPLATES.get(template_id)
    if not template:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Template with ID '{template_id}' not found."
        )

    pipeline = PipelineModel(
        name=template["name"],
        description=template["description"],
        graph_json=json.dumps(template["graph"])
    )
    db.add(pipeline)
    await db.commit()
    await db.refresh(pipeline)

    return {
        "id": pipeline.id,
        "name": pipeline.name,
        "description": pipeline.description,
        "graph_json": pipeline.graph_json,
        "created_at": pipeline.created_at,
        "updated_at": pipeline.updated_at
    }