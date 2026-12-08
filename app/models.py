"""Pydantic models for PulseBoard Studio."""
from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class PipelineCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)
    graph: dict[str, Any] | None = None


class PipelineUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    graph: dict[str, Any] | None = None
