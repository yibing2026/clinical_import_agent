"""Upload endpoints — accepts files and triggers the import pipeline.

Task persistence: In-memory dict (fastest) + Redis cache + PostgreSQL (durable).
"""

import asyncio
import json
import math
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd
from fastapi import APIRouter, BackgroundTasks, File, Form, UploadFile, HTTPException

from clinical_import_agent.models.enums import IssueSeverity, IssueType, TaskStatus
from clinical_import_agent.models.schemas import (
    UploadRequest,
    TaskSummary,
    DryRunResult,
    InventoryResult,
    MappingPlan,
    QualityReview,
    ImportIssue,
)
from clinical_import_agent.config import get_settings
from clinical_import_agent.utils.logging import get_logger

logger_upload = get_logger(__name__)

router = APIRouter(prefix="/tasks", tags=["tasks"])

# ── Task store — in-memory primary, Redis+PG for durability ─
_tasks: dict[uuid.UUID, dict] = {}


def _new_task(
    task_id: uuid.UUID,
    hospital_name: str,
    hospital_code: str,
    file_count: int,
) -> dict:
    """Create the canonical in-memory view of a durable import task."""
    now = datetime.now(timezone.utc)
    task = {
        "task_id": task_id,
        "status": TaskStatus.UPLOADING.value,
        "progress_pct": 0.0,
        "current_step": "Receiving files",
        "hospital_name": hospital_name,
        "hospital_code": hospital_code,
        "file_count": file_count,
        "error_message": None,
        "created_at": now,
        "updated_at": now,
        "inventory": None,
        "mapping_plan": None,
        "quality_review": None,
        "import_issues": [],
        "dry_run_result": None,
        "export_path": None,
        "_privacy_actions": [],
        "_tables": {},
    }
    _tasks[task_id] = task
    return task


def _table_state_dir(task_id: uuid.UUID) -> Path:
    return get_settings().upload_dir / str(task_id) / ".task_state"


def _save_tables(task_id: uuid.UUID, tables: dict[str, pd.DataFrame]) -> None:
    """Persist dry-run tables without serializing DataFrames into Redis or PG."""
    state_dir = _table_state_dir(task_id)
    state_dir.mkdir(parents=True, exist_ok=True)
    manifest: list[dict[str, str]] = []
    for index, (table_name, dataframe) in enumerate(tables.items()):
        filename = f"table_{index}.json"
        # Mixed-type columns (strings + floats) break JSON round-trip.
        # We convert object columns cell-by-cell: NaN-like values become
        # JSON null, everything else becomes its string representation.
        df = dataframe.copy()
        for col in df.columns:
            if df[col].dtype == object:
                df[col] = df[col].apply(
                    lambda v: None if pd.isna(v) or v in ("NaT", "None")
                    else str(v) if v is not None else None
                )
        (state_dir / filename).write_text(
            df.to_json(orient="table", date_format="iso", force_ascii=False),
            encoding="utf-8",
        )
        manifest.append({"name": table_name, "file": filename})
    (state_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False), encoding="utf-8"
    )


def _load_tables(task_id: uuid.UUID) -> dict[str, pd.DataFrame]:
    """Restore previously persisted dry-run tables after an application restart."""
    state_dir = _table_state_dir(task_id).resolve()
    manifest_path = state_dir / "manifest.json"
    if not manifest_path.is_file():
        return {}
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        tables: dict[str, pd.DataFrame] = {}
        for item in manifest:
            filename = str(item["file"])
            table_path = (state_dir / filename).resolve()
            if table_path.parent != state_dir or not table_path.is_file():
                raise ValueError("Invalid persisted table path")
            tables[str(item["name"])] = pd.read_json(table_path, orient="table")
        return tables
    except Exception as exc:
        logger_upload.warning("Unable to restore tables for task %s: %s", task_id, exc)
        return {}


def _get_task(task_id: uuid.UUID) -> dict:
    if task_id not in _tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    return _tasks[task_id]


async def _get_task_or_load(task_id: uuid.UUID) -> dict:
    """Load a task from Redis/PG after a worker restart."""
    task = _tasks.get(task_id)
    if task is not None:
        return task

    try:
        from clinical_import_agent.db.redis import get_cached_task
        cached = await get_cached_task(str(task_id))
        if cached:
            cached["task_id"] = uuid.UUID(str(cached["task_id"]))
            _tasks[task_id] = cached
            return cached
    except Exception:
        pass

    try:
        from clinical_import_agent.db.models import TaskRecord
        from clinical_import_agent.db.session import async_session_factory
        async with async_session_factory() as session:
            record = await session.get(TaskRecord, task_id)
        if record is not None:
            task = {
                "task_id": record.task_id,
                "status": record.status,
                "progress_pct": record.progress_pct or 0.0,
                "current_step": record.current_step or "",
                "hospital_name": record.hospital_name,
                "hospital_code": record.hospital_code,
                "file_count": record.file_count or 0,
                "error_message": record.error_message,
                "created_at": record.created_at or datetime.now(timezone.utc),
                "updated_at": record.updated_at or datetime.now(timezone.utc),
                "inventory": record.inventory_json,
                "mapping_plan": record.mapping_plan_json,
                "quality_review": record.quality_review_json,
                "dry_run_result": record.dry_run_result_json,
                "import_issues": [],
                "_privacy_actions": record.privacy_actions_json or [],
                "export_path": record.export_path,
            }
            if task["inventory"]:
                task["inventory"] = InventoryResult.model_validate(task["inventory"])
            if task["mapping_plan"]:
                task["mapping_plan"] = MappingPlan.model_validate(task["mapping_plan"])
            if task["quality_review"]:
                task["quality_review"] = QualityReview.model_validate(task["quality_review"])
            task["_tables"] = _load_tables(task_id)
            _tasks[task_id] = task
            return task
    except Exception:
        pass

    raise HTTPException(status_code=404, detail="Task not found")


def _update_task(task_id: uuid.UUID, **kwargs) -> None:
    """Update in-memory task + fire-and-forget Redis/PG persistence.

    Gracefully skips updates for tasks that don't exist in memory
    (e.g. after a hot-reload restarted the worker and the in-memory
    dict was lost while a background task was still running).
    """
    if task_id not in _tasks:
        logger_upload.warning(
            "_update_task called for unknown task %s (likely lost after worker restart). Skipping.",
            task_id,
        )
        return
    _tasks[task_id].update(kwargs)
    _tasks[task_id]["updated_at"] = datetime.now(timezone.utc)

    # Fire-and-forget persistence to Redis
    try:
        asyncio.ensure_future(_persist_task_to_redis(task_id))
        asyncio.ensure_future(_persist_task_to_pg(task_id))
    except Exception:
        pass


async def _persist_task_to_redis(task_id: uuid.UUID) -> None:
    """Persist task state to Redis cache."""
    try:
        from clinical_import_agent.db.redis import cache_task
        task = _tasks.get(task_id)
        if task:
            await cache_task(str(task_id), _serialize_task(task))
    except Exception:
        pass  # Redis is opportunistic


async def _persist_task_to_pg(task_id: uuid.UUID) -> None:
    """Persist task state to PostgreSQL."""
    try:
        from clinical_import_agent.db.models import TaskRecord
        from clinical_import_agent.db.session import async_session_factory

        task = _tasks.get(task_id)
        if not task:
            return

        async with async_session_factory() as session:
            async with session.begin():
                record = await session.get(TaskRecord, task_id)
                if record is None:
                    record = TaskRecord(id=task_id, task_id=task_id)
                    session.add(record)

                record.hospital_name = task.get("hospital_name", "")
                record.hospital_code = task.get("hospital_code", "")
                record.status = task.get("status", "pending")
                record.progress_pct = task.get("progress_pct", 0.0)
                record.current_step = task.get("current_step", "")
                record.file_count = task.get("file_count", 0)
                record.error_message = task.get("error_message")
                record.inventory_json = _json_safe(task.get("inventory"))
                record.mapping_plan_json = _json_safe(task.get("mapping_plan"))
                record.quality_review_json = _json_safe(task.get("quality_review"))
                record.dry_run_result_json = _json_safe(task.get("dry_run_result"))
                record.privacy_actions_json = _json_safe(task.get("_privacy_actions"))
                record.export_path = task.get("export_path")
                record.updated_at = datetime.now(timezone.utc)
    except Exception as exc:
        logger_upload.warning("Task %s was not persisted to PostgreSQL: %s", task_id, exc)


async def mark_interrupted_tasks_failed() -> int:
    """Make reload-interrupted work visible instead of leaving it indefinitely pending."""
    try:
        from sqlalchemy import select
        from clinical_import_agent.db.models import TaskRecord
        from clinical_import_agent.db.session import async_session_factory

        active_statuses = [
            TaskStatus.UPLOADING.value,
            TaskStatus.PARSING.value,
            TaskStatus.BUILDING_INVENTORY.value,
            TaskStatus.ANALYZING.value,
            TaskStatus.GENERATING_CODE.value,
            TaskStatus.VALIDATING.value,
            TaskStatus.TRANSFORMING.value,
            TaskStatus.PRIVACY_CHECK.value,
            TaskStatus.QUALITY_CHECK.value,
            TaskStatus.IMPORTING.value,
        ]
        async with async_session_factory() as session:
            async with session.begin():
                result = await session.execute(
                    select(TaskRecord).where(TaskRecord.status.in_(active_statuses))
                )
                records = list(result.scalars())
                for record in records:
                    record.status = TaskStatus.FAILED.value
                    record.current_step = "Task interrupted by application restart"
                    record.error_message = (
                        "The application restarted while this task was running. "
                        "Please retry the import."
                    )
                    record.updated_at = datetime.now(timezone.utc)
        return len(records)
    except Exception as exc:
        logger_upload.warning("Interrupted-task recovery skipped: %s", exc)
        return 0


def _normalize_json(value):
    """Recursively normalize values to be JSON-serializable.

    Handles numpy/pandas types that may appear in Any-typed Pydantic fields
    (e.g. SourceFieldEntry.sample_values, QualityIssue.before_fix/after_fix).
    """
    if value is None or isinstance(value, (str, bool)):
        return value
    # numpy / pandas scalars — unwrap to Python native, then fall through
    # to the float/int checks below (do NOT return yet)
    if hasattr(value, "item") and callable(value.item):
        try:
            value = value.item()
        except (ValueError, TypeError):
            pass
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        # Coerce whole-number floats to int — Pydantic int fields reject 100.0
        if value == int(value) and not (value != value):  # not NaN
            return int(value)
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _normalize_json(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_normalize_json(v) for v in value]
    # pandas Timestamp, NaT, etc.
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat()
        except Exception:
            pass
    return str(value)


def _json_safe(value):
    """Convert any task value into JSON-safe Python types.

    All values go through _normalize_json, which strips numpy scalars,
    coerces whole-number floats to int, and recursively cleans dicts/lists.
    """
    # Pydantic models → Python dicts first, then normalize
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="python")
    # Let _normalize_json handle everything: scalars, dicts, lists, numpy
    return _normalize_json(value)


def _serialize_task(task: dict) -> dict:
    """Convert task dict to JSON-safe form for Redis."""
    safe = {}
    for k, v in task.items():
        if k != "_tables":
            safe[k] = _json_safe(v)
    return safe

@router.post(
    "/upload",
    response_model=TaskSummary,
    openapi_extra={
        "requestBody": {
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["hospital_name", "hospital_code", "files"],
                        "properties": {
                            "hospital_name": {"type": "string", "description": "医院名称"},
                            "hospital_code": {"type": "string", "description": "医院编码"},
                            "description": {"type": "string", "description": "自然语言描述"},
                            "files": {"type": "array", "items": {"type": "string", "format": "binary"}, "description": "数据文件（xlsx/xls/csv/pdf/zip/tar/tgz）"},
                        },
                    },
                }
            }
        },
    },
)
async def upload_files(
    background_tasks: BackgroundTasks,
    hospital_name: str = Form(..., description="医院名称"),
    hospital_code: str = Form(..., description="医院编码"),
    description: str = Form(default="", description="自然语言描述"),
    files: list[UploadFile] = File(..., description="数据文件（xlsx/xls/csv/pdf/zip/tar/tgz）"),
) -> TaskSummary:
    """Upload clinical data files and kick off the import pipeline.

    Supports: xlsx, xls, csv, pdf, zip, tar, tgz.
    """
    task_id = uuid.uuid4()
    task = _new_task(task_id, hospital_name, hospital_code, len(files))

    # Validate files
    max_size = get_settings().max_upload_size_mb * 1024 * 1024
    file_contents: list[tuple[str, bytes]] = []
    total_size = 0
    for f in files:
        content = await f.read()
        if len(content) > max_size:
            raise HTTPException(
                status_code=413,
                detail=f"File '{f.filename}' exceeds {get_settings().max_upload_size_mb} MB limit",
            )
        total_size += len(content)
        if total_size > max_size:
            raise HTTPException(
                status_code=413,
                detail=f"Total upload exceeds {get_settings().max_upload_size_mb} MB limit",
            )
        file_contents.append((f.filename or "unknown", content))

    # The task must exist durably before the background work begins. Otherwise
    # a refresh or reload can leave the UI with an unresolvable task ID.
    await _persist_task_to_pg(task_id)

    # Schedule the pipeline in the background
    background_tasks.add_task(
        _run_pipeline,
        task_id,
        hospital_name,
        hospital_code,
        description,
        file_contents,
    )

    return TaskSummary(**task)


# ── Pipeline runner (background) ──────────────────────────

async def _run_pipeline(
    task_id: uuid.UUID,
    hospital_name: str,
    hospital_code: str,
    description: str,
    file_contents: list[tuple[str, bytes]],
) -> None:
    """Execute the full import pipeline — one deterministic sequence."""
    try:
        # ── Step 0: Store uploaded files to disk ──────────────
        _update_task(task_id, status=TaskStatus.UPLOADING.value,
                     current_step="Storing uploaded files", progress_pct=5)

        from clinical_import_agent.services.file_service import FileService
        file_svc = FileService()
        for fname, content in file_contents:
            file_svc.store_upload(task_id, fname, content)

        _update_task(task_id, status=TaskStatus.PARSING.value,
                     current_step="Starting import pipeline", progress_pct=10)

        await _run_deterministic_pipeline(
            task_id, hospital_name, hospital_code, description
        )

    except Exception as exc:
        import traceback
        _update_task(
            task_id,
            status=TaskStatus.FAILED.value,
            error_message=f"{type(exc).__name__}: {exc}",
            current_step="Pipeline failed",
        )
        logger_upload.error(
            "Pipeline failed for task %s: %s\n%s",
            task_id, exc, traceback.format_exc(),
        )


async def _transform_with_retry(
    task_id: uuid.UUID,
    transform_svc,
    mapping_plan,
    parsed: list,
    inventory,
    hospital_name: str,
    hospital_code: str,
    description: str,
    issues: list,
    max_sandbox_retries: int = 2,
) -> dict:
    """Execute the LLM-generated transformation in the sandbox.

    If the sandbox raises a RuntimeError (KeyError, NameError, etc.),
    the error message is fed back to the LLM so it can fix the generated
    code and try again — up to *max_sandbox_retries* additional attempts.
    """
    from clinical_import_agent.services.llm_service import LLMService
    from clinical_import_agent.services.mapping_service import MappingService

    last_sandbox_error: str | None = None
    plan = mapping_plan

    for sb_attempt in range(max_sandbox_retries + 1):
        try:
            tables = transform_svc.transform(task_id, plan, parsed)
            return tables
        except (RuntimeError, ValueError, TypeError) as exc:
            last_sandbox_error = f"{type(exc).__name__}: {exc}"
            logger_upload.warning(
                "Sandbox execution failed for task %s (attempt %d/%d): %s",
                task_id, sb_attempt + 1, max_sandbox_retries + 1, last_sandbox_error,
            )
            if sb_attempt >= max_sandbox_retries:
                raise

            # Feed the runtime error back to LLM for a fix
            _update_task(
                task_id,
                current_step=f"Sandbox error — LLM fixing code (attempt {sb_attempt + 1})",
            )
            try:
                llm = LLMService()
                plan = await llm.regenerate(
                    inventory, hospital_name, hospital_code, description,
                    previous_error=(
                        f"The transformation program was rejected at runtime:\n"
                        f"```\n{last_sandbox_error}\n```\n"
                        f"Fix the program so it executes without errors."
                    ),
                )
                if task_id in _tasks:
                    _tasks[task_id]["mapping_plan"] = plan
                # Cache the corrected plan so it can be reused
                try:
                    mapping_svc = MappingService()
                    mapping_svc._fingerprint.store(
                        mapping_svc._fingerprint.compute(hospital_code, parsed), plan)
                except Exception:
                    pass
            except Exception as llm_exc:
                logger_upload.error(
                    "LLM regeneration also failed for task %s: %s", task_id, llm_exc,
                )
                issues.append(ImportIssue(
                    task_id=task_id,
                    source_file="[sandbox_retry]",
                    issue_type=IssueType.LLM_RESPONSE_INVALID.value,
                    severity=IssueSeverity.ERROR.value,
                    description=f"LLM fix failed after sandbox error: {llm_exc}",
                ))
                raise RuntimeError(
                    f"Sandbox execution failed ({last_sandbox_error}) "
                    f"and LLM could not fix it: {llm_exc}"
                ) from exc

    # Unreachable, but type-safety
    raise RuntimeError(f"Sandbox execution failed: {last_sandbox_error}")


async def _run_deterministic_pipeline(
    task_id: uuid.UUID,
    hospital_name: str,
    hospital_code: str,
    description: str,
) -> None:
    """Run the single authoritative parse-to-dry-run workflow."""
    from clinical_import_agent.services.file_service import FileService
    from clinical_import_agent.services.parser_service import ParserService
    from clinical_import_agent.services.inventory_service import InventoryService
    from clinical_import_agent.services.mapping_service import MappingService
    from clinical_import_agent.services.transform_service import TransformService
    from clinical_import_agent.services.privacy_service import PrivacyService
    from clinical_import_agent.services.quality_service import QualityService

    file_svc = FileService()
    leaf_files = file_svc.extract_all(task_id)

    # Parse
    _update_task(task_id, status=TaskStatus.PARSING.value,
                 current_step="Parsing files", progress_pct=15)
    parser = ParserService()
    parsed = []
    for p in leaf_files:
        rel = str(p.relative_to(file_svc._upload_dir / str(task_id)))
        parsed.append(parser.parse(p, rel))

    # Inventory
    _update_task(task_id, status=TaskStatus.BUILDING_INVENTORY.value,
                 current_step="Building field inventory", progress_pct=25)
    inv_svc = InventoryService()
    inventory = inv_svc.build(task_id, hospital_code, parsed)
    if task_id in _tasks:
        _tasks[task_id]["inventory"] = inventory

    # Mapping (LLM + RAG, with retries for JSON/AST errors internally)
    _update_task(task_id, status=TaskStatus.GENERATING_CODE.value,
                 current_step="Generating mapping plan via LLM", progress_pct=35)
    mapping_svc = MappingService()
    mapping_plan, mapping_issues = await mapping_svc.generate(
        task_id, inventory, parsed,
        hospital_name, hospital_code, description,
    )
    if task_id in _tasks:
        _tasks[task_id]["mapping_plan"] = mapping_plan
        _tasks[task_id]["import_issues"].extend(mapping_issues)

    # ── Transform + sandbox, with runtime-error feedback to LLM ──
    _update_task(task_id, status=TaskStatus.TRANSFORMING.value,
                 current_step="Executing transformation program", progress_pct=50)
    transform_svc = TransformService()
    tables = await _transform_with_retry(
        task_id, transform_svc, mapping_plan, parsed,
        inventory, hospital_name, hospital_code, description,
        mapping_issues,
    )

    # Privacy
    _update_task(task_id, status=TaskStatus.PRIVACY_CHECK.value,
                 current_step="Applying privacy protection", progress_pct=65)
    privacy_svc = PrivacyService()
    tables, privacy_actions = privacy_svc.protect(task_id, tables)

    # Quality
    _update_task(task_id, status=TaskStatus.QUALITY_CHECK.value,
                 current_step="Running quality checks", progress_pct=75)
    quality_svc = QualityService()
    review = quality_svc.review(task_id, tables)
    tables, review = quality_svc.auto_fix(tables, review)
    if task_id in _tasks:
        _tasks[task_id]["quality_review"] = review

    # Ready for dry-run
    _update_task(
        task_id,
        status=TaskStatus.DRY_RUN_READY.value,
        current_step="Awaiting user confirmation for dry-run",
        progress_pct=85,
    )
    if task_id in _tasks:
        _tasks[task_id]["_tables"] = tables
        _tasks[task_id]["_privacy_actions"] = privacy_actions
    _save_tables(task_id, tables)

    # Persist metadata after the table artifacts are durable, so a refresh can
    # restore the dry-run without relying on the old worker's memory.
    await _persist_task_to_pg(task_id)
