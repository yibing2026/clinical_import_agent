"""Export and program-cache management endpoints."""

from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from clinical_import_agent.api.upload import _tasks, _get_task_or_load
from clinical_import_agent.models.enums import TaskStatus
from clinical_import_agent.services.fingerprint_service import FingerprintService

router = APIRouter(prefix="", tags=["export"])


@router.get("/tasks/{task_id}/export")
async def export_task(task_id: UUID):
    """Download the export zip for a completed task."""
    task = await _get_task_or_load(task_id)

    if task["status"] != TaskStatus.COMPLETED.value:
        raise HTTPException(
            status_code=409,
            detail=f"Task not yet completed. Current status: {task['status']}",
        )

    export_path = task.get("export_path")
    if not export_path:
        raise HTTPException(status_code=404, detail="Export not found")

    return FileResponse(
        export_path,
        media_type="application/zip",
        filename=f"clinical_import_{task_id}.zip",
    )


@router.get("/programs")
async def list_programs():
    """List all cached transformation programs."""
    fp_svc = FingerprintService()
    return {"programs": fp_svc.list_cached()}


@router.delete("/programs/{fingerprint}")
async def delete_program(fingerprint: str):
    """Remove a cached transformation program."""
    fp_svc = FingerprintService()
    removed = fp_svc.remove(fingerprint)
    if not removed:
        raise HTTPException(status_code=404, detail="Program not found")
    return {"status": "deleted", "fingerprint": fingerprint}
