"""Public API schemas for inference and tenant training workflows."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ProtectRequest(BaseModel):
    tenant_id: str = Field(min_length=1, max_length=63)
    text: str = Field(min_length=1, max_length=500_000)
    policy: Literal["mask", "review", "block"] = "mask"
    include_values: bool = False
    return_source: bool = False


class EntitySpan(BaseModel):
    label: str
    start: int
    end: int
    confidence: float = Field(ge=0, le=1)
    text: str | None = None


class ProtectResponse(BaseModel):
    decision: Literal["MASK", "ALLOW", "REVIEW", "BLOCK"]
    sanitized_text: str | None
    entities: list[EntitySpan]
    risk_score: float = Field(ge=0, le=1)
    model_version: str
    source_text: str | None = None


class SampleInput(BaseModel):
    text: str = Field(min_length=1, max_length=100_000)
    entities: dict[str, list[str]]


class LabelInput(BaseModel):
    name: str = Field(min_length=1, max_length=48)
    description: str = Field(min_length=3, max_length=240)
    sample: SampleInput | None = None


class JobResponse(BaseModel):
    id: str
    tenant_id: str
    kind: str
    status: str
    created_at: str
    updated_at: str
    detail: str | None = None


class ModelResponse(BaseModel):
    tenant_id: str
    active_version: str | None
    labels: dict[str, str]
    versions: list[dict[str, object]]