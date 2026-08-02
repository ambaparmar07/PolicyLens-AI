from enum import StrEnum

from pydantic import BaseModel


class ServiceStatus(StrEnum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


class HealthResponse(BaseModel):
    api: ServiceStatus
    postgresql: ServiceStatus
    weaviate: ServiceStatus
    redis: ServiceStatus = ServiceStatus.UNAVAILABLE
    worker: ServiceStatus = ServiceStatus.UNAVAILABLE
    version: str

