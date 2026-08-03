import structlog
from celery import Celery

from app.core.config import get_settings

logger = structlog.get_logger(__name__)
settings = get_settings()

celery_app = Celery(
    "policylens",
    broker=settings.job_broker_url,
    backend=settings.job_result_backend_url,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_always_eager=settings.celery_task_always_eager,
    task_eager_propagates=settings.celery_task_eager_propagates,
    task_default_queue="default",
    task_queues={
        "high": {"exchange": "high", "routing_key": "high"},
        "default": {"exchange": "default", "routing_key": "default"},
        "low": {"exchange": "low", "routing_key": "low"},
        "system": {"exchange": "system", "routing_key": "system"},
    },
    task_routes={
        "app.worker.tasks.process_and_index_document": {"queue": "default"},
        "app.worker.tasks.retry_document_processing": {"queue": "high"},
        "app.worker.tasks.bulk_reindex": {"queue": "low"},
        "app.worker.tasks.system_maintenance": {"queue": "system"},
    },
    task_soft_time_limit=int(settings.document_processing_soft_timeout_seconds),
    task_time_limit=int(settings.document_processing_task_timeout_seconds),
    result_expires=settings.job_status_retention_seconds,
    worker_concurrency=settings.worker_concurrency,
    worker_send_task_events=True,
    task_send_sent_event=True,
    broker_connection_retry_on_startup=True,
)
