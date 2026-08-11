"""Task status, dry-run, and import-confirmation endpoints."""

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException

from clinical_import_agent.models.enums import TaskStatus
from clinical_import_agent.models.schemas import (
    TaskSummary,
    InventoryResult,
    MappingPlan,
    QualityReview,
    DryRunResult,
)
from clinical_import_agent.api.upload import _tasks, _get_task_or_load, _update_task

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("/{task_id}", response_model=TaskSummary)
async def get_task_status(task_id: UUID) -> TaskSummary:
    """Get the current status of an import task."""
    task = await _get_task_or_load(task_id)
    return TaskSummary(**task)


@router.get("/{task_id}/inventory", response_model=InventoryResult)
async def get_inventory(task_id: UUID) -> InventoryResult:
    """Get the source field inventory for a task."""
    task = await _get_task_or_load(task_id)
    if task["status"] not in (
        TaskStatus.DRY_RUN_READY.value,
        TaskStatus.IMPORTING.value,
        TaskStatus.COMPLETED.value,
    ):
        raise HTTPException(status_code=409, detail="Inventory not yet available")
    inventory = task.get("inventory")
    if inventory is None:
        raise HTTPException(status_code=404, detail="Inventory data not found for this task")
    return inventory


@router.get("/{task_id}/mapping", response_model=MappingPlan)
async def get_mapping_plan(task_id: UUID) -> MappingPlan:
    """Get the mapping plan (excludes transformation program code)."""
    task = await _get_task_or_load(task_id)
    if task.get("mapping_plan") is None:
        raise HTTPException(status_code=404, detail="Mapping plan not yet generated")
    plan = task["mapping_plan"]
    # Never return the actual transformation program code via API
    plan_dict = plan.model_dump() if hasattr(plan, "model_dump") else plan
    plan_dict.pop("transformation_program", None)
    return plan_dict


@router.get("/{task_id}/quality", response_model=QualityReview)
async def get_quality_review(task_id: UUID) -> QualityReview:
    """Get the quality review results."""
    task = await _get_task_or_load(task_id)
    if task.get("quality_review") is None:
        raise HTTPException(status_code=404, detail="Quality review not yet completed")
    return task["quality_review"]


@router.post("/{task_id}/dry-run", response_model=DryRunResult)
async def execute_dry_run(task_id: UUID) -> DryRunResult:
    """Execute a dry-run: preview all standard tables without writing to DB."""
    task = await _get_task_or_load(task_id)

    if task["status"] != TaskStatus.DRY_RUN_READY.value:
        # Distinguish between "still processing" (retry) and "permanently failed/other"
        if task["status"] in (TaskStatus.FAILED.value, TaskStatus.CANCELLED.value, TaskStatus.COMPLETED.value):
            raise HTTPException(
                status_code=422,
                detail=f"Task cannot be previewed (status: {task['status']}). "
                       f"{task.get('error_message', 'Please re-upload to start a new pipeline.')}",
            )
        raise HTTPException(
            status_code=409,
            detail=f"Task is not ready for dry-run. Current status: {task['status']}",
        )

    tables = task.get("_tables", {})
    if not tables:
        # Try recovering from disk (worker may have restarted)
        from clinical_import_agent.api.upload import _load_tables
        tables = _load_tables(task_id)
        if task_id in _tasks:
            _tasks[task_id]["_tables"] = tables
    if not tables:
        raise HTTPException(
            status_code=409,
            detail="This task has no preview tables. The pipeline may have been interrupted "
                   "by a server restart. Please re-upload the file to start a new pipeline.",
        )
    mapping_plan = task.get("mapping_plan")
    quality_review = task.get("quality_review")
    privacy_actions = task.get("_privacy_actions", [])

    from clinical_import_agent.models.schemas import DryRunTablePreview
    previews = []
    for tname, df in tables.items():
        previews.append(DryRunTablePreview(
            table_name=tname,
            row_count=len(df),
            column_count=len(df.columns),
            columns=list(df.columns),
            sample_rows=df.head(5).where(df.notna(), None).to_dict(orient="records"),
        ))

    _update_task(task_id, current_step="Dry-run complete — awaiting import confirmation")

    return DryRunResult(
        task_id=task_id,
        tables=previews,
        mapping_plan=mapping_plan,
        quality_review=quality_review,
        privacy_actions=privacy_actions,
    )


@router.post("/{task_id}/import", response_model=TaskSummary)
async def confirm_import(task_id: UUID, background_tasks: BackgroundTasks) -> TaskSummary:
    """After dry-run review, confirm and write to the database."""
    task = await _get_task_or_load(task_id)

    if task["status"] != TaskStatus.DRY_RUN_READY.value:
        if task["status"] in (TaskStatus.FAILED.value, TaskStatus.CANCELLED.value, TaskStatus.COMPLETED.value):
            raise HTTPException(
                status_code=422,
                detail=f"Task cannot be imported (status: {task['status']}). "
                       f"{task.get('error_message', 'Please re-upload to start a new pipeline.')}",
            )
        raise HTTPException(
            status_code=409,
            detail=f"Task must be in dry_run_ready state. Current: {task['status']}",
        )

    tables = task.get("_tables", {})
    if not tables:
        raise HTTPException(
            status_code=409,
            detail="This task has no in-memory tables after restart; rerun the pipeline before importing.",
        )

    _update_task(
        task_id,
        status=TaskStatus.IMPORTING.value,
        current_step="Writing to database",
        progress_pct=90,
    )

    background_tasks.add_task(
        _do_import,
        task_id,
        tables,
        task.get("mapping_plan"),
        task.get("quality_review"),
        task.get("import_issues", []),
        task.get("_privacy_actions", []),
    )

    return TaskSummary(**task)


async def _do_import(
    task_id: UUID,
    tables: dict,
    mapping_plan,
    quality_review,
    import_issues: list,
    privacy_actions: list,
) -> None:
    """Background task: write data to PostgreSQL and export."""
    try:
        from clinical_import_agent.services.db_service import DBService
        from clinical_import_agent.services.export_service import ExportService

        task_data = _tasks.get(task_id, {})
        if not task_data:
            from clinical_import_agent.utils.logging import get_logger
            get_logger("api.tasks").error("Task %s not found in memory during import", task_id)
            return

        # Safety net: LLM-generated code may forget namespace/hospital_code
        hospital_code = task_data.get("hospital_code", "UNKNOWN")
        tables_with_hospital = {"patient", "encounter", "sample", "lab_item",
                                "culture_item", "imaging_item", "pathogen_detection"}
        for tname in tables_with_hospital:
            if tname not in tables:
                continue
            df = tables[tname]
            if tname == "patient" and ("namespace" not in df.columns or df["namespace"].isna().all()):
                df["namespace"] = hospital_code
            if "hospital_code" not in df.columns or df["hospital_code"].isna().all():
                df["hospital_code"] = hospital_code

        db_svc = DBService()
        await db_svc.ensure_schema()
        await db_svc.write_tables(tables)

        if mapping_plan and quality_review:
            await db_svc.write_audit_records(
                task_id, mapping_plan, quality_review, import_issues
            )

        # Export
        export_svc = ExportService()
        export_path = export_svc.export(
            task_id,
            hospital_code=task_data.get("hospital_code", "UNKNOWN"),
            hospital_name=task_data.get("hospital_name", ""),
            tables=tables,
            mapping_plan=mapping_plan,
            quality_review=quality_review,
            import_issues=import_issues,
        )

        _update_task(
            task_id,
            status=TaskStatus.COMPLETED.value,
            current_step="Import complete",
            progress_pct=100,
        )
        _update_task(task_id, export_path=str(export_path))

    except Exception as exc:
        import traceback
        _update_task(
            task_id,
            status=TaskStatus.FAILED.value,
            error_message=f"Import failed: {type(exc).__name__}: {exc}",
            current_step="Import failed",
        )
        from clinical_import_agent.utils.logging import get_logger
        get_logger("api.tasks").error(
            "Import failed for task %s: %s\n%s",
            task_id, exc, traceback.format_exc(),
        )
