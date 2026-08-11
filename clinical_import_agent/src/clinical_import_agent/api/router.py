"""Main API router — mounts all sub-routers."""

from fastapi import APIRouter

from clinical_import_agent.api.upload import router as upload_router
from clinical_import_agent.api.tasks import router as tasks_router
from clinical_import_agent.api.export import router as export_router
from clinical_import_agent.api.chat import router as chat_router

router = APIRouter(prefix="/api/v1")

router.include_router(upload_router)
router.include_router(tasks_router)
router.include_router(export_router)
router.include_router(chat_router)
