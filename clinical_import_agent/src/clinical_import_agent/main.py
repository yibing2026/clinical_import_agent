"""FastAPI application entry point for the Clinical Import Agent."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse

from clinical_import_agent.api.router import router as api_router
from clinical_import_agent.config import get_settings
from clinical_import_agent.utils.logging import setup_logging, get_logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown lifecycle."""
    setup_logging()
    logger = get_logger("main")
    settings = get_settings()
    settings.ensure_dirs()
    settings.validate_llm_configuration()
    try:
        # Auto-create the database if it doesn't exist, then ensure all tables.
        # Both are best-effort so the demo mode still starts without PG.
        from clinical_import_agent.services.db_service import DBService
        db_svc = DBService()
        await db_svc.ensure_database()
        await db_svc.ensure_schema()
        from clinical_import_agent.api.upload import mark_interrupted_tasks_failed
        interrupted = await mark_interrupted_tasks_failed()
        if interrupted:
            logger.warning("Marked %d restart-interrupted task(s) as failed", interrupted)
    except Exception as exc:
        logger.warning("Database schema initialization skipped: %s", exc)
    logger.info("Clinical Import Agent starting (host=%s:%d)", settings.app_host, settings.app_port)
    yield
    logger.info("Clinical Import Agent shutting down")


def create_app() -> FastAPI:
    """Build and return the FastAPI application."""
    settings = get_settings()

    app = FastAPI(
        title="Clinical Import Agent",
        description="Multi-Center Hospital Clinical Data Auto-Import Agent",
        version="0.1.0",
        lifespan=lifespan,
    )

    # CORS — allow frontend dev
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(api_router)

    # Serve static files
    static_dir = Path(__file__).parent / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @app.get("/")
    async def root():
        """Serve the upload form."""
        upload_html = Path(__file__).parent / "static" / "upload.html"
        if upload_html.exists():
            return FileResponse(upload_html)
        return {"message": "Clinical Import Agent API", "docs": "/docs"}

    @app.get("/chat")
    async def chat():
        """Redirect to the main page (chat is now a tab on the upload page)."""
        return RedirectResponse(url="/?tab=chat", status_code=302)

    @app.get("/health")
    async def health_check():
        return {"status": "ok", "version": "0.1.0"}

    return app


# ── uvicorn entry point ────────────────────────────────────

app = create_app()

if __name__ == "__main__":
    import uvicorn
    settings = get_settings()
    uvicorn.run(
        "clinical_import_agent.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=True,
        log_level=settings.log_level.lower(),
    )
