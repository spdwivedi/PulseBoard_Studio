from datetime import datetime
from typing import Optional, Any
from pydantic import BaseModel, Field

class PipelineCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    graph_json: Optional[str] = None
    graph: Optional[Any] = None

class PipelineUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    graph_json: Optional[str] = None
    graph: Optional[Any] = None

class PipelineOut(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    graph_json: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True