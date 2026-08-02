from typing import Any
from uuid import uuid4

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import ApplicationError
from app.schemas.error import ErrorDetail, ErrorResponse

logger = structlog.get_logger(__name__)


def _response(status_code: int, code: str, message: str, details: Any = None) -> JSONResponse:
    payload = ErrorResponse(
        error=ErrorDetail(code=code, message=message, details=details),
        request_id=str(uuid4()),
    )
    return JSONResponse(status_code=status_code, content=payload.model_dump(mode="json"))


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApplicationError)
    async def application_exception_handler(
        _request: Request, exception: ApplicationError
    ) -> JSONResponse:
        return _response(
            exception.status_code,
            exception.code,
            exception.message,
            exception.details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        _request: Request, exception: StarletteHTTPException
    ) -> JSONResponse:
        return _response(exception.status_code, "http_error", str(exception.detail))

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exception: RequestValidationError
    ) -> JSONResponse:
        return _response(422, "validation_error", "Request validation failed", exception.errors())

    @app.exception_handler(Exception)
    async def unexpected_exception_handler(request: Request, exception: Exception) -> JSONResponse:
        logger.exception(
            "unhandled_exception",
            path=request.url.path,
            exception_type=type(exception).__name__,
        )
        return _response(500, "internal_server_error", "An unexpected error occurred")
