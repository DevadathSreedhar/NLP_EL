"""Pydantic v2 request and response schemas for the kobs FastAPI backend."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from kobs.text.clean_stages import StageConfig, StageId


class PipelineRunRequest(BaseModel):
    """Request payload for POST /api/v1/pipeline/run."""

    stages: dict[StageId, StageConfig] | None = None
    preset: Literal["raw", "minimal", "standard", "aggressive"] | None = None
    domains: list[str] = Field(default_factory=list)
    async_mode: bool = False


class PipelineRunResponse(BaseModel):
    """Response for POST /api/v1/pipeline/run."""

    config_hash: str
    job_id: str | None = None
    result: dict[str, Any] | None = None


class NotebookEntryCreate(BaseModel):
    """Create a Lab Notebook entry with chart params and team observation/inference."""

    view: str
    title: str = ""
    params: dict[str, Any] = Field(default_factory=dict)
    config_hash: str = ""
    observation: str = ""
    inference: str = ""
    tags: list[str] = Field(default_factory=list)
    rubric_step: str | None = None
    created_by: str = "team"


class NotebookEntryUpdate(BaseModel):
    """Update fields on an existing Lab Notebook entry."""

    title: str | None = None
    observation: str | None = None
    inference: str | None = None
    tags: list[str] | None = None
    rubric_step: str | None = None
    sort_order: int | None = None


class SegCompareRequest(BaseModel):
    """Request to segment text across all available sentence segmenters."""

    text: str


class SegAnnotationSubmit(BaseModel):
    """Submit or adjudicate gold sentence boundaries for a candidate window."""

    candidate_id: str
    annotator: str = "annotator_1"
    gold_offsets: list[int]
    adjudicated: bool = False
    notes: str = ""


class ExportReportRequest(BaseModel):
    """Trigger report bundle generation."""

    config_hash: str | None = None
    include_pdf: bool = True


class ExportPhase2Request(BaseModel):
    """Trigger Phase-2 corpus and model artifact export."""

    config_hash: str | None = None
    seed: int = 42
