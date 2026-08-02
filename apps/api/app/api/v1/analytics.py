from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import authorize_workspace_route
from app.models.document import Document, DocumentStatus
from app.models.document_processing_job import (
    DocumentProcessingJob,
    JobStatus,
)
from app.models.retrieval_analytics import AnswerFeedbackLog, SearchQueryLog

router = APIRouter(
    prefix="/workspaces/{workspace_id}/analytics",
    dependencies=[Depends(authorize_workspace_route)],
)


@router.get("/usage")
async def get_usage_analytics(
    workspace_id: UUID,
    session: DatabaseSession,
) -> dict[str, Any]:
    total_searches = await session.scalar(
        select(func.count()).where(SearchQueryLog.workspace_id == workspace_id)
    )
    total_documents = await session.scalar(
        select(func.count()).where(
            Document.workspace_id == workspace_id,
            Document.status != DocumentStatus.DELETED,
        )
    )
    avg_latency = await session.scalar(
        select(func.avg(SearchQueryLog.latency_ms)).where(SearchQueryLog.workspace_id == workspace_id)
    )
    feedback_positive = await session.scalar(
        select(func.count()).where(
            AnswerFeedbackLog.workspace_id == workspace_id,
            AnswerFeedbackLog.thumbs_up == True,  # noqa: E712
        )
    )
    feedback_negative = await session.scalar(
        select(func.count()).where(
            AnswerFeedbackLog.workspace_id == workspace_id,
            AnswerFeedbackLog.thumbs_up == False,  # noqa: E712
        )
    )
    hallucinations = await session.scalar(
        select(func.count()).where(
            AnswerFeedbackLog.workspace_id == workspace_id,
            AnswerFeedbackLog.is_hallucination == True,  # noqa: E712
        )
    )

    return {
        "workspace_id": str(workspace_id),
        "total_searches": total_searches or 0,
        "total_documents": total_documents or 0,
        "average_latency_ms": round(float(avg_latency or 0.0), 2),
        "feedback_positive": feedback_positive or 0,
        "feedback_negative": feedback_negative or 0,
        "hallucinations_reported": hallucinations or 0,
    }


@router.get("/searches")
async def get_search_analytics(
    workspace_id: UUID,
    session: DatabaseSession,
    limit: int = 50,
) -> dict[str, Any]:
    result = await session.execute(
        select(SearchQueryLog)
        .where(SearchQueryLog.workspace_id == workspace_id)
        .order_by(SearchQueryLog.created_at.desc())
        .limit(limit)
    )
    logs = list(result.scalars())
    return {
        "items": [
            {
                "id": str(log.id),
                "query_text": log.query_text,
                "latency_ms": log.latency_ms,
                "retrieved_chunks_count": log.retrieved_chunks_count,
                "embedding_model": log.embedding_model,
                "llm_model": log.llm_model,
                "answer_generated": log.answer_generated,
                "created_at": log.created_at.isoformat(),
            }
            for log in logs
        ],
        "total": len(logs),
    }


@router.get("/documents")
async def get_document_analytics(
    workspace_id: UUID,
    session: DatabaseSession,
) -> dict[str, Any]:
    searchable = await session.scalar(
        select(func.count()).where(
            Document.workspace_id == workspace_id,
            Document.status == DocumentStatus.SEARCHABLE,
        )
    )
    processing = await session.scalar(
        select(func.count()).where(
            Document.workspace_id == workspace_id,
            Document.status == DocumentStatus.PROCESSING,
        )
    )
    failed = await session.scalar(
        select(func.count()).where(
            Document.workspace_id == workspace_id,
            Document.status == DocumentStatus.FAILED,
        )
    )
    return {
        "workspace_id": str(workspace_id),
        "searchable_documents": searchable or 0,
        "processing_documents": processing or 0,
        "failed_documents": failed or 0,
    }


@router.get("/models")
async def get_model_analytics(
    workspace_id: UUID,
    session: DatabaseSession,
) -> dict[str, Any]:
    return {
        "workspace_id": str(workspace_id),
        "default_embedding_model": "text-embedding-3-small",
        "default_llm_model": "gpt-4o",
        "retrieval_strategy": "hybrid",
    }
