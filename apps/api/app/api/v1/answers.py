from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import CurrentUser, authorize_workspace_route
from app.core.config import get_settings
from app.core.exceptions import DebugEndpointDisabledError
from app.embeddings.factory import create_embedding_provider
from app.llm.factory import create_llm_provider
from app.models.answer import AnswerStatus
from app.query_rewrite.factory import create_query_rewriter
from app.reranking.factory import create_reranker
from app.schemas.answer import (
    AnswerCreateRequest,
    AnswerHistoryListResponse,
    GroundedAnswerResponse,
)
from app.services.grounded_answer import GroundedAnswerService
from app.services.retrieval import RetrievalService
from app.vectorstore.factory import create_weaviate_repository

router = APIRouter(
    prefix="/workspaces/{workspace_id}/answers",
    dependencies=[Depends(authorize_workspace_route)],
)


def _service(session: DatabaseSession) -> GroundedAnswerService:
    settings = get_settings()
    retrieval = RetrievalService(
        session,
        create_embedding_provider(settings),
        create_weaviate_repository(settings),
        create_query_rewriter(settings),
        create_reranker(settings),
        settings,
    )
    return GroundedAnswerService(
        session,
        retrieval,
        create_llm_provider(settings),
        settings,
    )


@router.post("", response_model=GroundedAnswerResponse)
async def answer_question(
    workspace_id: UUID,
    payload: AnswerCreateRequest,
    session: DatabaseSession,
    user: CurrentUser,
) -> GroundedAnswerResponse:
    service = _service(session)
    try:
        return await service.answer(
            workspace_id, **payload.model_dump(), created_by_user_id=user.id
        )
    finally:
        await service.close()


@router.post("/debug", response_model=GroundedAnswerResponse)
async def debug_answer(
    workspace_id: UUID,
    payload: AnswerCreateRequest,
    session: DatabaseSession,
    user: CurrentUser,
) -> GroundedAnswerResponse:
    if not get_settings().enable_debug_endpoints:
        raise DebugEndpointDisabledError
    values = payload.model_dump()
    values["include_debug"] = True
    service = _service(session)
    try:
        return await service.answer(
            workspace_id, **values, created_by_user_id=user.id
        )
    finally:
        await service.close()


@router.get("", response_model=AnswerHistoryListResponse)
async def list_answers(
    workspace_id: UUID,
    session: DatabaseSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    answer_status: Annotated[AnswerStatus | None, Query(alias="status")] = None,
) -> AnswerHistoryListResponse:
    service = _service(session)
    try:
        return await service.list_history(
            workspace_id, limit=limit, offset=offset, status=answer_status
        )
    finally:
        await service.close()


@router.get("/{answer_id}", response_model=GroundedAnswerResponse)
async def get_answer(
    workspace_id: UUID,
    answer_id: UUID,
    session: DatabaseSession,
) -> GroundedAnswerResponse:
    service = _service(session)
    try:
        return await service.get_history(workspace_id, answer_id)
    finally:
        await service.close()
