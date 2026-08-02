from fastapi import APIRouter, Request

from app.core.config import Settings, get_settings
from app.schemas.health import HealthResponse
from app.services.health import HealthService

router = APIRouter()


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Get API and dependency health",
)
async def get_health(request: Request) -> HealthResponse:
    settings: Settings = get_settings()
    service = HealthService(settings=settings, http_client=request.app.state.http_client)
    return await service.check()
