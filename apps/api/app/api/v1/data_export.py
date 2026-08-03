import csv
import io
import json
from collections.abc import AsyncGenerator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import authorize_workspace_route
from app.models.identity import AuditEvent
from app.models.retrieval_analytics import SearchQueryLog

router = APIRouter(
    prefix="/workspaces/{workspace_id}/export",
    dependencies=[Depends(authorize_workspace_route)],
)


@router.get("/audit-logs")
async def export_audit_logs(
    workspace_id: UUID,
    session: DatabaseSession,
    format: Annotated[str, Query()] = "csv",
) -> StreamingResponse:
    result = await session.execute(
        select(AuditEvent)
        .where(AuditEvent.workspace_id == workspace_id)
        .order_by(AuditEvent.created_at.desc())
    )
    logs = list(result.scalars())

    if format.lower() == "json":

        async def json_generator() -> AsyncGenerator[str, None]:
            yield "[\n"
            first = True
            for log in logs:
                if not first:
                    yield ",\n"
                first = False
                record = {
                    "id": str(log.id),
                    "action": log.action,
                    "resource_type": log.resource_type,
                    "resource_id": str(log.resource_id) if log.resource_id else None,
                    "actor_user_id": str(log.actor_user_id) if log.actor_user_id else None,
                    "created_at": log.created_at.isoformat(),
                }
                yield json.dumps(record)
            yield "\n]"

        return StreamingResponse(
            json_generator(),
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename=audit_logs_{workspace_id}.json"},
        )

    # CSV streaming default
    async def csv_generator() -> AsyncGenerator[str, None]:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            ["id", "action", "resource_type", "resource_id", "actor_user_id", "created_at"]
        )
        yield output.getvalue()
        output.seek(0)
        output.truncate(0)

        for log in logs:
            writer.writerow(
                [
                    str(log.id),
                    log.action,
                    log.resource_type,
                    str(log.resource_id) if log.resource_id else "",
                    str(log.actor_user_id) if log.actor_user_id else "",
                    log.created_at.isoformat(),
                ]
            )
            yield output.getvalue()
            output.seek(0)
            output.truncate(0)

    return StreamingResponse(
        csv_generator(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=audit_logs_{workspace_id}.csv"},
    )


@router.get("/analytics")
async def export_analytics(
    workspace_id: UUID,
    session: DatabaseSession,
    format: Annotated[str, Query()] = "csv",
) -> StreamingResponse:
    result = await session.execute(
        select(SearchQueryLog)
        .where(SearchQueryLog.workspace_id == workspace_id)
        .order_by(SearchQueryLog.created_at.desc())
    )
    logs = list(result.scalars())

    async def csv_generator() -> AsyncGenerator[str, None]:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "id",
                "query_text",
                "latency_ms",
                "retrieved_chunks_count",
                "embedding_model",
                "llm_model",
                "created_at",
            ]
        )
        yield output.getvalue()
        output.seek(0)
        output.truncate(0)

        for log in logs:
            writer.writerow(
                [
                    str(log.id),
                    log.query_text,
                    log.latency_ms,
                    log.retrieved_chunks_count,
                    log.embedding_model,
                    log.llm_model,
                    log.created_at.isoformat(),
                ]
            )
            yield output.getvalue()
            output.seek(0)
            output.truncate(0)

    return StreamingResponse(
        csv_generator(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=analytics_{workspace_id}.csv"},
    )
