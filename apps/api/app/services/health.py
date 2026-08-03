import asyncio

import httpx
import structlog
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.session import engine
from app.schemas.health import HealthResponse, ServiceStatus

logger = structlog.get_logger(__name__)


class HealthService:
    def __init__(self, settings: Settings, http_client: httpx.AsyncClient) -> None:
        self._settings = settings
        self._http_client = http_client

    async def check(self) -> HealthResponse:
        postgres_status, weaviate_status, redis_status, worker_status = await asyncio.gather(
            self._check_postgresql(),
            self._check_weaviate(),
            self._check_redis(),
            self._check_worker(),
        )
        return HealthResponse(
            api=ServiceStatus.HEALTHY,
            postgresql=postgres_status,
            weaviate=weaviate_status,
            redis=redis_status,
            worker=worker_status,
            version=self._settings.version,
        )

    async def _check_postgresql(self) -> ServiceStatus:
        try:
            async with asyncio.timeout(self._settings.health_check_timeout):
                async with engine.connect() as connection:
                    await connection.execute(text("SELECT 1"))
            return ServiceStatus.HEALTHY
        except (OSError, SQLAlchemyError, TimeoutError) as exception:
            logger.warning("postgresql_health_check_failed", reason=type(exception).__name__)
            return ServiceStatus.UNAVAILABLE

    async def _check_weaviate(self) -> ServiceStatus:
        base_url = str(self._settings.weaviate_url).rstrip("/")
        ready_url = f"{base_url}/v1/.well-known/ready"
        schema_url = f"{base_url}/v1/schema/{self._settings.weaviate_collection_name}"
        try:
            response = await self._http_client.get(ready_url)
            if not response.is_success:
                return ServiceStatus.UNAVAILABLE
            schema_response = await self._http_client.get(schema_url)
            return ServiceStatus.HEALTHY if schema_response.is_success else ServiceStatus.DEGRADED
        except httpx.HTTPError as exception:
            logger.warning("weaviate_health_check_failed", reason=type(exception).__name__)
            return ServiceStatus.UNAVAILABLE

    async def _check_redis(self) -> ServiceStatus:
        if not self._settings.background_jobs_enabled:
            return ServiceStatus.HEALTHY
        try:
            import redis.asyncio as aioredis

            async with asyncio.timeout(self._settings.health_check_timeout):
                client = aioredis.from_url(self._settings.job_broker_url)
                try:
                    await client.ping()
                finally:
                    await client.aclose()
            return ServiceStatus.HEALTHY

        except Exception as exception:
            logger.warning("redis_health_check_failed", reason=type(exception).__name__)
            return ServiceStatus.UNAVAILABLE

    async def _check_worker(self) -> ServiceStatus:
        if not self._settings.background_jobs_enabled:
            return ServiceStatus.HEALTHY
        try:
            from app.worker.celery_app import celery_app

            async with asyncio.timeout(self._settings.health_check_timeout):
                pings = await asyncio.to_thread(celery_app.control.inspect().ping)
                if pings:
                    return ServiceStatus.HEALTHY
            return ServiceStatus.UNAVAILABLE
        except Exception as exception:
            logger.warning("worker_health_check_failed", reason=type(exception).__name__)
            return ServiceStatus.UNAVAILABLE
