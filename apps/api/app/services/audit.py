from __future__ import annotations

from uuid import UUID

import structlog
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.identity import AuditEvent
from app.repositories.identity import AuditRepository

logger = structlog.get_logger(__name__)
SENSITIVE_KEYS = {
    "access_token",
    "api_key",
    "authorization",
    "content",
    "password",
    "refresh_token",
    "secret",
    "token",
    "token_hash",
}


def _sanitize_value(value: object, depth: int) -> object | None:
    if depth > 3:
        return None
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, str):
        return value if len(value) <= 500 else None
    if isinstance(value, dict):
        return sanitize_audit_metadata(value, _depth=depth + 1)
    if isinstance(value, list | tuple):
        return [item for raw in value[:20] if (item := _sanitize_value(raw, depth + 1)) is not None]
    return None


def sanitize_audit_metadata(
    values: dict[str, object] | None, *, _depth: int = 0
) -> dict[str, object]:
    if not values:
        return {}
    sanitized: dict[str, object] = {}
    for key, value in values.items():
        normalized_key = key.casefold().replace("-", "_")
        if normalized_key in SENSITIVE_KEYS:
            continue
        safe_value = _sanitize_value(value, _depth)
        if safe_value is not None:
            sanitized[key[:100]] = safe_value
    return sanitized


class AuditService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._repository = AuditRepository(session)

    async def record(
        self,
        *,
        action: str,
        resource_type: str,
        outcome: str,
        workspace_id: UUID | None = None,
        actor_user_id: UUID | None = None,
        resource_id: UUID | None = None,
        metadata: dict[str, object] | None = None,
        request_id: str | None = None,
    ) -> None:
        if not self._settings.audit_log_enabled:
            return
        event = AuditEvent(
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            metadata_json=sanitize_audit_metadata(metadata),
            request_id=request_id,
        )
        try:
            nested = self._session.begin_nested()
            if hasattr(nested, "__aenter__"):
                async with nested:
                    await self._repository.add(event)
            else:
                if hasattr(nested, "close"):
                    nested.close()
                await self._repository.add(event)
        except SQLAlchemyError:
            if self._settings.audit_log_strict:
                raise
            logger.exception("audit_event_write_failed", action=action)
