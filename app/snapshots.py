import json
from datetime import datetime
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, Column, Integer, String, Text, DateTime, ForeignKey

from app.db import get_db
from app.models import Base, PipelineModel

class SnapshotModel(Base):
    __tablename__ = "snapshots"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    pipeline_id = Column(Integer, ForeignKey("pipelines.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(255), nullable=True)
    graph_json = Column(Text, nullable=False, default="{}")
    created_at = Column(DateTime, default=datetime.utcnow)

router = APIRouter(prefix="/api/pipelines", tags=["snapshots"])

class SnapshotCreate(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    label: Optional[str] = Field(None, max_length=255)
    graph_state: Optional[str] = None
    graph_json: Optional[str] = None

@router.post("/{pid}/snapshots", status_code=status.HTTP_201_CREATED)
async def create_snapshot(
    pid: int,
    payload: Optional[SnapshotCreate] = None,
    db: AsyncSession = Depends(get_db)
):
    pipeline = await db.get(PipelineModel, pid)
    if not pipeline:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pipeline not found"
        )

    snap_name = None
    if payload:
        snap_name = payload.label or payload.name
    if not snap_name:
        snap_name = f"Snapshot {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}"

    g_json = pipeline.graph_json or "{}"
    if payload and payload.graph_state:
        g_json = payload.graph_state
    elif payload and payload.graph_json:
        g_json = payload.graph_json

    snapshot = SnapshotModel(
        pipeline_id=pid,
        name=snap_name,
        graph_json=g_json
    )
    db.add(snapshot)
    await db.commit()
    await db.refresh(snapshot)

    return {
        "id": snapshot.id,
        "pipeline_id": snapshot.pipeline_id,
        "name": snapshot.name,
        "label": snapshot.name,
        "graph_json": snapshot.graph_json,
        "created_at": snapshot.created_at
    }

@router.get("/{pid}/snapshots")
async def list_snapshots(pid: int, db: AsyncSession = Depends(get_db)):
    pipeline = await db.get(PipelineModel, pid)
    if not pipeline:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pipeline not found"
        )

    stmt = select(SnapshotModel).where(SnapshotModel.pipeline_id == pid).order_by(SnapshotModel.id.desc())
    res = await db.execute(stmt)
    snapshots = res.scalars().all()

    return [
        {
            "id": s.id,
            "pipeline_id": s.pipeline_id,
            "name": s.name,
            "label": s.name,
            "graph_json": s.graph_json,
            "created_at": s.created_at
        }
        for s in snapshots
    ]

@router.post("/{pid}/snapshots/restore")
async def restore_snapshot(
    pid: int,
    snapshot_id: Optional[int] = None,
    payload: Optional[Dict[str, Any]] = None,
    db: AsyncSession = Depends(get_db)
):
    pipeline = await db.get(PipelineModel, pid)
    if not pipeline:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pipeline not found"
        )

    target_snapshot_id = snapshot_id
    if not target_snapshot_id and payload and "snapshot_id" in payload:
        target_snapshot_id = payload["snapshot_id"]

    if target_snapshot_id:
        snapshot = await db.get(SnapshotModel, target_snapshot_id)
        if not snapshot or snapshot.pipeline_id != pid:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Snapshot not found for this pipeline"
            )
    else:
        stmt = select(SnapshotModel).where(SnapshotModel.pipeline_id == pid).order_by(SnapshotModel.id.desc()).limit(1)
        res = await db.execute(stmt)
        snapshot = res.scalar_one_or_none()
        if not snapshot:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No snapshots available for restoration"
            )

    pipeline.graph_json = snapshot.graph_json
    await db.commit()
    await db.refresh(pipeline)

    return {
        "id": pipeline.id,
        "name": pipeline.name,
        "description": pipeline.description,
        "graph_json": pipeline.graph_json,
        "snapshot_id": snapshot.id,
        "message": f"Pipeline {pid} restored successfully from snapshot {snapshot.id}"
    }
