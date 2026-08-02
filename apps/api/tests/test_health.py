from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.health import ServiceStatus


def test_health_endpoint_reports_dependency_statuses() -> None:
    with (
        patch(
            "app.services.health.HealthService._check_postgresql",
            new=AsyncMock(return_value=ServiceStatus.HEALTHY),
        ),
        patch(
            "app.services.health.HealthService._check_weaviate",
            new=AsyncMock(return_value=ServiceStatus.HEALTHY),
        ),
        patch(
            "app.services.health.HealthService._check_redis",
            new=AsyncMock(return_value=ServiceStatus.HEALTHY),
        ),
        patch(
            "app.services.health.HealthService._check_worker",
            new=AsyncMock(return_value=ServiceStatus.HEALTHY),
        ),
        TestClient(app) as client,
    ):
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "api": "healthy",
        "postgresql": "healthy",
        "weaviate": "healthy",
        "redis": "healthy",
        "worker": "healthy",
        "version": "0.1.0",
    }



def test_unknown_route_uses_consistent_error_schema() -> None:
    with TestClient(app) as client:
        response = client.get("/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "http_error"
    assert body["error"]["message"] == "Not Found"
    assert body["request_id"]


def test_cors_allows_configured_frontend_origin() -> None:
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/health",
            headers={"Origin": "http://localhost:3000"},
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
