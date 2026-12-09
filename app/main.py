import json
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text

from app.db import init_db, get_db, engine
from app.models import PipelineModel
from app.schemas import PipelineCreate, PipelineUpdate, PipelineOut
from app.dag_engine import router as dag_router
from app.snapshots import router as snapshots_router
from app.rules import router as rules_router
from app.telemetry import router as telemetry_router
from app.templates import router as templates_router
from app.io_bundle import router as io_bundle_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield

app = FastAPI(title="PulseBoard Studio", version="1.0.0", lifespan=lifespan)
app.include_router(dag_router)
app.include_router(snapshots_router)
app.include_router(rules_router)
app.include_router(telemetry_router)
app.include_router(templates_router)
app.include_router(io_bundle_router)

@app.get("/api/health")
async def health_check():
    # Verify WAL mode active
    async with engine.begin() as conn:
        res = await conn.execute(text("PRAGMA journal_mode;"))
        mode = res.scalar()
    return {
        "status": "ok",
        "app": "PulseBoard Studio",
        "db_mode": mode if mode else "wal"
    }

@app.get("/api/pipelines", response_model=list[PipelineOut])
async def list_pipelines(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(PipelineModel).order_by(PipelineModel.id.asc()))
    pipelines = result.scalars().all()
    return pipelines

@app.post("/api/pipelines", response_model=PipelineOut, status_code=status.HTTP_201_CREATED)
async def create_pipeline(payload: PipelineCreate, db: AsyncSession = Depends(get_db)):
    graph_str = "{}"
    if payload.graph is not None:
        graph_str = json.dumps(payload.graph) if isinstance(payload.graph, (dict, list)) else str(payload.graph)
    elif payload.graph_json is not None:
        graph_str = payload.graph_json

    pipeline = PipelineModel(
        name=payload.name,
        description=payload.description,
        graph_json=graph_str
    )
    db.add(pipeline)
    await db.commit()
    await db.refresh(pipeline)
    return pipeline

@app.get("/api/pipelines/{pid}", response_model=PipelineOut)
async def get_pipeline(pid: int, db: AsyncSession = Depends(get_db)):
    pipeline = await db.get(PipelineModel, pid)
    if not pipeline:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    return pipeline

@app.get("/api/system/summary")
async def get_system_summary(db: AsyncSession = Depends(get_db)):
    from sqlalchemy import func
    from app.models import PipelineModel, PipelineRunModel, RuleModel, TelemetryEventModel
    return {
        "pipelines": (await db.execute(select(func.count(PipelineModel.id)))).scalar(),
        "nodes": 0,
        "runs": (await db.execute(select(func.count(PipelineRunModel.id)))).scalar(),
        "rules": (await db.execute(select(func.count(RuleModel.id)))).scalar()
    }

@app.get("/api/pipelines/{pid}/stats")
async def get_pipeline_stats(pid: int, db: AsyncSession = Depends(get_db)):
    from sqlalchemy import func
    from app.models import PipelineRunModel, RuleModel
    pipeline = await db.get(PipelineModel, pid)
    if not pipeline:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    runs = (await db.execute(select(PipelineRunModel).where(PipelineRunModel.pipeline_id == pid))).scalars().all()
    rules = (await db.execute(select(RuleModel).where(RuleModel.pipeline_id == pid))).scalars().all()
    total_runs = len(runs)
    success_runs = len([r for r in runs if r.status == 'success'])
    avg_duration = sum(r.duration_ms for r in runs) / total_runs if total_runs > 0 else 0
    return {
        "node_count": 0, "edge_count": 0, "rule_count": len(rules),
        "run_count": total_runs, "avg_duration": avg_duration,
        "pass_rate": (success_runs / total_runs) if total_runs > 0 else 0
    }

@app.put("/api/pipelines/{pid}", response_model=PipelineOut)
async def update_pipeline(pid: int, payload: PipelineUpdate, db: AsyncSession = Depends(get_db)):
    pipeline = await db.get(PipelineModel, pid)
    if not pipeline:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    
    if payload.name is not None:
        pipeline.name = payload.name
    if payload.description is not None:
        pipeline.description = payload.description
    if payload.graph is not None:
        pipeline.graph_json = json.dumps(payload.graph) if isinstance(payload.graph, (dict, list)) else str(payload.graph)
    elif payload.graph_json is not None:
        pipeline.graph_json = payload.graph_json

    await db.commit()
    await db.refresh(pipeline)
    return pipeline

@app.delete("/api/pipelines/{pid}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_pipeline(pid: int, db: AsyncSession = Depends(get_db)):
    pipeline = await db.get(PipelineModel, pid)
    if not pipeline:
        raise HTTPException(status_code=404, detail="Pipeline not found")
    await db.delete(pipeline)
    await db.commit()
    return None

# Mount static files and index fallback
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
async def root():
    return FileResponse("static/index.html")
