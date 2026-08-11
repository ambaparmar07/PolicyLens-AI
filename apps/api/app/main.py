from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from app.api.router import api_router
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.db.session import dispose_database_engine

settings = get_settings()
configure_logging(settings.log_level)
logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    application.state.http_client = httpx.AsyncClient(timeout=settings.health_check_timeout)
    logger.info("application_started", version=settings.version, environment=settings.environment)
    yield
    await application.state.http_client.aclose()
    await dispose_database_engine()
    logger.info("application_stopped")


def create_app() -> FastAPI:
    application = FastAPI(
        title=settings.name,
        version=settings.version,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=[str(origin).rstrip("/") for origin in settings.cors_origins],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def add_security_headers(request, call_next):
        response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; object-src 'none';"
        return response

    register_exception_handlers(application)

    application.include_router(api_router, prefix="/api/v1")

    @application.get("/metrics", response_class=PlainTextResponse)
    async def metrics() -> PlainTextResponse:
        from sqlalchemy import func, select

        from app.db.session import async_session_factory
        from app.models.document import Document, DocumentStatus
        from app.models.document_dead_letter import DocumentDeadLetter
        from app.models.document_outbox import DocumentOutboxEvent, OutboxStatus
        from app.models.document_processing_job import (
            ACTIVE_JOB_STATUSES,
            DocumentProcessingJob,
            JobStatus,
        )

        async with async_session_factory() as session:
            active_jobs = await session.scalar(
                select(func.count()).where(DocumentProcessingJob.status.in_(ACTIVE_JOB_STATUSES))
            )
            completed_jobs = await session.scalar(
                select(func.count()).where(DocumentProcessingJob.status == JobStatus.COMPLETED)
            )
            failed_jobs = await session.scalar(
                select(func.count()).where(DocumentProcessingJob.status == JobStatus.FAILED)
            )
            pending_outbox = await session.scalar(
                select(func.count()).where(DocumentOutboxEvent.status == OutboxStatus.PENDING)
            )
            failed_outbox = await session.scalar(
                select(func.count()).where(DocumentOutboxEvent.status == OutboxStatus.FAILED)
            )
            dead_letters = await session.scalar(
                select(func.count()).select_from(DocumentDeadLetter)
            )
            searchable_docs = await session.scalar(
                select(func.count()).where(Document.status == DocumentStatus.SEARCHABLE)
            )

        output = [
            "# HELP jobs_active_count Number of active document processing jobs",
            "# TYPE jobs_active_count gauge",
            f"jobs_active_count {active_jobs or 0}",
            "# HELP jobs_completed_count Number of completed processing jobs",
            "# TYPE jobs_completed_count counter",
            f"jobs_completed_count {completed_jobs or 0}",
            "# HELP jobs_failed_count Number of failed processing jobs",
            "# TYPE jobs_failed_count counter",
            f"jobs_failed_count {failed_jobs or 0}",
            "# HELP outbox_pending_count Number of pending outbox events",
            "# TYPE outbox_pending_count gauge",
            f"outbox_pending_count {pending_outbox or 0}",
            "# HELP outbox_failed_count Number of failed outbox events",
            "# TYPE outbox_failed_count gauge",
            f"outbox_failed_count {failed_outbox or 0}",
            "# HELP dead_letter_count Number of dead letter records",
            "# TYPE dead_letter_count gauge",
            f"dead_letter_count {dead_letters or 0}",
            "# HELP searchable_documents_count Number of searchable documents",
            "# TYPE searchable_documents_count gauge",
            f"searchable_documents_count {searchable_docs or 0}",
        ]
        return PlainTextResponse("\n".join(output) + "\n", media_type="text/plain; version=0.0.4")

    return application


app = create_app()
