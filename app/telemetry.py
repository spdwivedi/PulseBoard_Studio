from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from typing import List, Optional
import time

router = APIRouter(prefix="/api/pipelines", tags=["telemetry"])

# In-memory storage for telemetry events per pipeline
# Key: pipeline_id, Value: List of event dicts
TELEMETRY_STORE = {}

class TelemetryEmitPayload(BaseModel):
    level: str = Field("INFO", description="Telemetry level: INFO, WARN, ERROR")
    message: str = Field(..., description="Telemetry event log message")
    latency_ms: float = Field(0.0, description="Measured latency in milliseconds")
    latency: Optional[float] = Field(None, description="Alternative field for latency")
    step_id: Optional[str] = Field(None, description="Optional associated pipeline step ID")

@router.get("/{pid}/telemetry")
def get_telemetry(pid: str, level: str = Query("ALL", regex="^(ALL|INFO|WARN|ERROR)$")):
    events = TELEMETRY_STORE.get(pid, [])
    if level != "ALL":
        events = [e for e in events if e.get("level") == level]
    return events

@router.post("/{pid}/telemetry/emit")
def emit_telemetry(pid: str, payload: TelemetryEmitPayload):
    if pid not in TELEMETRY_STORE:
        TELEMETRY_STORE[pid] = []
    
    lat = payload.latency_ms if payload.latency_ms != 0.0 else (payload.latency or 0.0)
    event_id = f"tel_{pid}_{int(time.time() * 1000)}_{len(TELEMETRY_STORE[pid])}"
    event = {
        "id": event_id,
        "pipeline_id": pid,
        "level": payload.level.upper(),
        "message": payload.message,
        "latency_ms": lat,
        "step_id": payload.step_id,
        "timestamp": time.time()
    }
    TELEMETRY_STORE[pid].append(event)
    return {"status": "emitted", "event": event}

@router.delete("/{pid}/telemetry")
def clear_telemetry(pid: str):
    if pid in TELEMETRY_STORE:
        TELEMETRY_STORE[pid] = []
    return {"status": "cleared", "pipeline_id": pid}
