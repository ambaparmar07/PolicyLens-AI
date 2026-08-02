import time
from typing import Annotated

import redis.asyncio as aioredis
import structlog
from fastapi import Header, HTTPException, Request, status

from app.core.config import get_settings

logger = structlog.get_logger(__name__)


class RateLimitExceededError(HTTPException):
    def __init__(self, retry_after: int) -> None:
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "error": {
                    "code": "rate_limit_exceeded",
                    "message": "Too many requests. Please try again later.",
                }
            },
            headers={"Retry-After": str(retry_after)},
        )


async def check_rate_limit(
    request: Request,
    key_prefix: str,
    limit: int = 60,
    window_seconds: int = 60,
) -> None:
    settings = get_settings()
    if not settings.auth_required and settings.environment == "test":
        return

    client_ip = request.client.host if request.client else "unknown"
    auth_header = request.headers.get("Authorization", "")
    identifier = auth_header[:32] if auth_header else client_ip

    key = f"ratelimit:{key_prefix}:{identifier}"
    now = int(time.time())
    window_start = now - window_seconds

    try:
        client = aioredis.from_url(settings.job_broker_url)
        try:
            async with client.pipeline(transaction=True) as pipe:
                pipe.zremrangebyscore(key, 0, window_start)
                pipe.zadd(key, {f"{now}:{time.time_ns()}": now})
                pipe.zcard(key)
                pipe.expire(key, window_seconds)
                results = await pipe.execute()

            request_count = results[2]
            if request_count > limit:
                logger.warning(
                    "rate_limit_exceeded",
                    key_prefix=key_prefix,
                    identifier=identifier,
                    count=request_count,
                    limit=limit,
                )
                raise RateLimitExceededError(retry_after=window_seconds)
        finally:
            await client.aclose()
    except Exception as exc:
        if isinstance(exc, HTTPException):
            raise
        logger.warning("rate_limit_check_failed", reason=type(exc).__name__)
