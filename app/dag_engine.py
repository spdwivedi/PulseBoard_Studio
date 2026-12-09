import json
import time
from typing import Dict, List, Any, Set, Tuple
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db import get_db
from app.models import PipelineModel, PipelineRunModel, TelemetryEventModel

router = APIRouter(prefix="/api/pipelines", tags=["dag_engine"])


def validate_dag(graph: Dict[str, Any]) -> Dict[str, Any]:

    nodes = graph.get("nodes", [])
    edges = graph.get("edges", [])

    node_ids: List[str] = [str(n.get("id")) for n in nodes if n.get("id") is not None]
    node_set = set(node_ids)

    # Calculate in-degree and adjacency
    in_degree: Dict[str, int] = {nid: 0 for nid in node_ids}
    adj: Dict[str, List[str]] = {nid: [] for nid in node_ids}
    reverse_adj: Dict[str, List[str]] = {nid: [] for nid in node_ids}
    connected_nodes: Set[str] = set()

    for edge in edges:
        u = str(edge.get("source"))
        v = str(edge.get("target"))

        if u in node_set and v in node_set:
            adj[u].append(v)
            reverse_adj[v].append(u)
            in_degree[v] = in_degree.get(v, 0) + 1
            connected_nodes.add(u)
            connected_nodes.add(v)

    # Disconnected node warnings
    warnings: List[str] = []
    if len(node_ids) > 1:
        for nid in node_ids:
            if nid not in connected_nodes:
                warnings.append(f"Node '{nid}' is disconnected from the main DAG flow.")

    # Kahn's Algorithm for Topological Sort & Cycle Detection
    queue: List[str] = [nid for nid in node_ids if in_degree[nid] == 0]
    topological_order: List[str] = []

    # Temporary copy of in_degree for Kahn's
    in_degree_copy = dict(in_degree)

    while queue:
        curr = queue.pop(0)
        topological_order.append(curr)

        for neighbor in adj[curr]:
            in_degree_copy[neighbor] -= 1
            if in_degree_copy[neighbor] == 0:
                queue.append(neighbor)

    valid = len(topological_order) == len(node_ids)
    cycles: List[str] = []

    if not valid:
        # Find nodes involved in cycle
        cycle_nodes = [nid for nid in node_ids if in_degree_copy[nid] > 0]
        cycles.append(f"Cycle detected involving nodes: {', '.join(cycle_nodes)}")
        topological_order = []

    # Latency / Critical-Path Estimation
    latency_map: Dict[str, int] = {}
    for n in nodes:
        nid = str(n.get("id"))
        lat_val = n.get("latency", 0)
        parsed_lat = 0
        if isinstance(lat_val, (int, float)):
            parsed_lat = int(lat_val)
        elif isinstance(lat_val, str):
            # Parse strings like "15ms", "100"
            clean_str = "".join(filter(str.isdigit, lat_val))
            if clean_str:
                parsed_lat = int(clean_str)
        latency_map[nid] = parsed_lat if parsed_lat > 0 else 10  # default 10ms per step

    # Calculate longest path (critical path)
    dist: Dict[str, int] = {nid: 0 for nid in node_ids}
    for nid in topological_order:
        dist[nid] = max(dist[nid], latency_map.get(nid, 10))
        for neighbor in adj[nid]:
            if dist[nid] + latency_map.get(neighbor, 10) > dist[neighbor]:
                dist[neighbor] = dist[nid] + latency_map.get(neighbor, 10)

    estimated_ms = max(dist.values()) if dist else 0

    return {
        "valid": valid,
        "order": topological_order,
        "cycles": cycles,
        "warnings": warnings,
        "estimated_ms": estimated_ms,
        "estimated_latency_ms": estimated_ms,
    }


@router.post("/{pid}/validate")
async def validate_pipeline_dag(pid: int, db: AsyncSession = Depends(get_db)):
    pipeline = await db.get(PipelineModel, pid)
    if not pipeline:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Pipeline not found"
        )

    try:
        graph = json.loads(pipeline.graph_json or "{}")
    except Exception:
        graph = {}

    res = validate_dag(graph)
    return res


@router.post("/{pid}/execute")
async def execute_pipeline(pid: int, db: AsyncSession = Depends(get_db)):
    pipeline = await db.get(PipelineModel, pid)
    if not pipeline:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Pipeline not found"
        )

    try:
        graph = json.loads(pipeline.graph_json or "{}")
    except Exception:
        graph = {}

    validation = validate_dag(graph)
    if not validation["valid"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "error": "Pipeline contains cycles or is invalid.",
                "cycles": validation["cycles"],
            },
        )

    start_time = time.time()
    steps_executed = []

    # Execute nodes in topological order
    for nid in validation["order"]:
        step_start = time.time()
        # Find node detail
        node_detail = next(
            (n for n in graph.get("nodes", []) if str(n.get("id")) == nid), {}
        )
        step_duration = int((time.time() - step_start) * 1000) + node_detail.get(
            "latency", 5
        )

        steps_executed.append(
            {
                "node_id": nid,
                "label": node_detail.get("label", nid),
                "status": "completed",
                "duration_ms": step_duration,
            }
        )

    total_duration_ms = int((time.time() - start_time) * 1000) + validation[
        "estimated_ms"
    ]

    # Create PipelineRun record
    run = PipelineRunModel(
        pipeline_id=pipeline.id,
        status="success",
        duration_ms=total_duration_ms,
        steps_json=json.dumps(steps_executed),
    )
    db.add(run)

    # Create TelemetryEvent record
    event = TelemetryEventModel(
        pipeline_id=pipeline.id,
        level="INFO",
        message=f"Pipeline '{pipeline.name}' (ID: {pipeline.id}) executed successfully across {len(steps_executed)} nodes.",
        metric_val=float(total_duration_ms),
    )
    db.add(event)

    await db.commit()
    await db.refresh(run)

    return {
        "run_id": run.id,
        "pipeline_id": pipeline.id,
        "status": run.status,
        "duration_ms": run.duration_ms,
        "steps": steps_executed,
    }


@router.get("/{pid}/runs")
async def get_pipeline_runs(pid: int, db: AsyncSession = Depends(get_db)):
    pipeline = await db.get(PipelineModel, pid)
    if not pipeline:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Pipeline not found"
        )

    stmt = (
        select(PipelineRunModel)
        .where(PipelineRunModel.pipeline_id == pid)
        .order_by(PipelineRunModel.id.desc())
    )
    res = await db.execute(stmt)
    runs = res.scalars().all()

    output = []
    for r in runs:
        try:
            steps = json.loads(r.steps_json)
        except Exception:
            steps = []
        output.append(
            {
                "id": r.id,
                "pipeline_id": r.pipeline_id,
                "status": r.status,
                "duration_ms": r.duration_ms,
                "steps": steps,
                "created_at": r.created_at,
            }
        )

    return output