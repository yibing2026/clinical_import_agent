"""Pydantic models for the entire application."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any, Optional
from uuid import UUID, uuid4

import numpy as np
from pydantic import BaseModel, Field, model_validator


def _sanitize_numbers(data: Any) -> Any:
    """Recursively convert numpy scalars and whole-number floats to int.

    Pydantic's Rust JSON serializer cannot coerce ``numpy.float64`` or
    plain Python floats in ``Any``/``dict`` fields, so this pre-cleans
    every value before validation or serialisation.
    """
    # ── numpy scalar → Python native ────────────────────────
    if hasattr(data, "item") and callable(data.item):
        try:
            data = data.item()
        except (ValueError, TypeError):
            pass

    # ── float that is really an integer → int ───────────────
    if isinstance(data, float):
        if math.isnan(data) or math.isinf(data):
            return None
        if data == int(data):
            return int(data)
        return data

    # ── recurse ─────────────────────────────────────────────
    if isinstance(data, dict):
        return {str(k): _sanitize_numbers(v) for k, v in data.items()}
    if isinstance(data, (list, tuple, set)):
        return [_sanitize_numbers(v) for v in data]

    return data


class SanitizedModel(BaseModel):
    """Base model that strips numpy types before validation."""

    @model_validator(mode="before")
    @classmethod
    def _sanitize(cls, data: Any) -> Any:
        return _sanitize_numbers(data)


# ═══════════════════════════════════════════════════════════════
# Upload & Task
# ═══════════════════════════════════════════════════════════════

class UploadRequest(SanitizedModel):
    """Metadata sent alongside file(s) by the frontend."""
    hospital_name: str = Field(..., min_length=1, max_length=200, description="医院名称")
    hospital_code: str = Field(..., min_length=1, max_length=50, description="医院编码（唯一标识）")
    description: str = Field(default="", max_length=5000, description="自然语言描述文件关系和字段含义")


class TaskSummary(SanitizedModel):
    """Lightweight task status returned to the frontend."""
    task_id: UUID
    status: str
    progress_pct: float = 0.0
    current_step: str = ""
    hospital_name: str
    hospital_code: str
    file_count: int = 0
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


# ═══════════════════════════════════════════════════════════════
# Source Field Inventory
# ═══════════════════════════════════════════════════════════════

class SourceFieldEntry(SanitizedModel):
    """One field discovered in a source file."""
    file_name: str
    file_path: str          # relative path inside upload
    sheet: str | None = None
    field_name: str
    sample_values: list[Any] = Field(default_factory=list, max_length=10)
    inferred_type: str = "string"       # string | integer | float | date | boolean
    missing_ratio: float = 0.0
    candidate_semantic: str = "unknown"
    privacy_risk: str = "none"


class SourceFileInventory(SanitizedModel):
    """Complete inventory of a single source file."""
    file_name: str
    file_path: str
    format: str
    sheets: list[str] = Field(default_factory=list)
    row_count: int = 0
    column_count: int = 0
    fields: list[SourceFieldEntry] = Field(default_factory=list)


class InventoryResult(SanitizedModel):
    """Aggregated inventory across all uploaded files."""
    task_id: UUID
    hospital_code: str
    files: list[SourceFileInventory] = Field(default_factory=list)
    total_fields: int = 0
    total_rows: int = 0


# ═══════════════════════════════════════════════════════════════
# Mapping Plan
# ═══════════════════════════════════════════════════════════════

class FieldMapping(SanitizedModel):
    """Maps one or more source fields to one target field."""
    source_file: str
    source_sheet: str | None = None
    source_fields: list[str] = Field(default_factory=list)
    target_table: str
    target_field: str
    transform_rule: str = ""       # human-readable description
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class RelationshipHint(SanitizedModel):
    """LLM-inferred relationship between tables/files."""
    from_file: str
    from_fields: list[str]
    to_file: str
    to_fields: list[str]
    relationship_type: str         # one_to_one | one_to_many | many_to_one
    description: str = ""


class MappingPlan(SanitizedModel):
    """Structured output from LLM: how to map source → standard tables."""
    task_id: UUID
    target_tables: list[str] = Field(default_factory=list)
    mappings: list[FieldMapping] = Field(default_factory=list)
    relationships: list[RelationshipHint] = Field(default_factory=list)
    transformation_program: str = ""   # Python code (to be validated)
    notes: str = ""


# ═══════════════════════════════════════════════════════════════
# Quality Review
# ═══════════════════════════════════════════════════════════════

class QualityIssue(SanitizedModel):
    """A single quality issue detected."""
    source_file: str
    field_name: str | None = None
    issue_type: str
    severity: str
    description: str
    row_count_affected: int = 0
    auto_fixable: bool = False
    fix_description: str | None = None
    fixed: bool = False
    before_fix: Any | None = None
    after_fix: Any | None = None


class QualityReview(SanitizedModel):
    """Complete quality review result."""
    task_id: UUID
    total_issues: int = 0
    issues_fixed: int = 0
    issues_remaining: int = 0
    issues: list[QualityIssue] = Field(default_factory=list)
    pre_fix_summary: str = ""
    post_fix_summary: str = ""


# ═══════════════════════════════════════════════════════════════
# Dry Run Result
# ═══════════════════════════════════════════════════════════════

class DryRunTablePreview(SanitizedModel):
    """Preview of a standard table before writing to DB."""
    table_name: str
    row_count: int
    column_count: int
    columns: list[str] = Field(default_factory=list)
    sample_rows: list[dict[str, Any]] = Field(default_factory=list, max_length=5)


class DryRunResult(SanitizedModel):
    """Complete dry-run preview."""
    task_id: UUID
    tables: list[DryRunTablePreview] = Field(default_factory=list)
    mapping_plan: MappingPlan | None = None
    quality_review: QualityReview | None = None
    privacy_actions: list[str] = Field(default_factory=list)


# ═══════════════════════════════════════════════════════════════
# Import Issue (audit log)
# ═══════════════════════════════════════════════════════════════

class ImportIssue(SanitizedModel):
    """Persistent audit record of an issue encountered during import."""
    id: UUID = Field(default_factory=uuid4)
    task_id: UUID
    source_file: str
    field_name: str | None = None
    issue_type: str
    severity: str
    description: str
    fixed: bool = False
    fix_description: str | None = None


# ═══════════════════════════════════════════════════════════════
# Export
# ═══════════════════════════════════════════════════════════════

class ExportManifest(SanitizedModel):
    """Manifest describing the contents of an export bundle."""
    task_id: UUID
    hospital_code: str
    hospital_name: str
    exported_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    standard_tables: list[str] = Field(default_factory=list)
    mapping_plan_included: bool = False
    quality_review_included: bool = False
    import_issues_included: bool = False
    programs_included: bool = False
    jsonl_included: bool = False
