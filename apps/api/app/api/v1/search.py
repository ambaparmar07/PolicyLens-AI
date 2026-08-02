from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.dependencies import DatabaseSession
from app.auth.dependencies import authorize_workspace_route
from app.core.config import get_settings
from app.core.exceptions import DebugEndpointDisabledError
from app.embeddings.factory import create_embedding_provider
from app.query_rewrite.factory import create_query_rewriter
from app.reranking.factory import create_reranker
from app.retrieval.models import RetrievalStrategy
from app.schemas.search import (
    RetrievalCompareResponse,
    RetrievalDebugRequest,
    RetrievalDebugResponse,
    RetrievalSearchRequest,
    RetrievalSearchResponse,
    SemanticSearchRequest,
    SemanticSearchResponse,
)
from app.services.retrieval import RetrievalService
from app.services.semantic_retrieval import SemanticRetrievalService
from app.vectorstore.factory import create_weaviate_repository

router = APIRouter(
    prefix="/workspaces/{workspace_id}/search",
    dependencies=[Depends(authorize_workspace_route)],
)


def _service(session: DatabaseSession) -> SemanticRetrievalService:
    settings = get_settings()
    return SemanticRetrievalService(
        session,
        create_embedding_provider(settings),
        create_weaviate_repository(settings),
        settings,
    )


def _retrieval_service(session: DatabaseSession) -> RetrievalService:
    settings = get_settings()
    return RetrievalService(
        session,
        create_embedding_provider(settings),
        create_weaviate_repository(settings),
        create_query_rewriter(settings),
        create_reranker(settings),
        settings,
    )


@router.post("", response_model=RetrievalSearchResponse)
async def search(
    workspace_id: UUID,
    payload: RetrievalSearchRequest,
    session: DatabaseSession,
) -> RetrievalSearchResponse:
    service = _retrieval_service(session)
    try:
        result = await service.search(workspace_id, **payload.model_dump())
        return RetrievalSearchResponse.model_validate(result, from_attributes=True)
    finally:
        await service.close()


@router.post("/keyword", response_model=RetrievalSearchResponse)
async def keyword_search(
    workspace_id: UUID,
    payload: RetrievalSearchRequest,
    session: DatabaseSession,
) -> RetrievalSearchResponse:
    service = _retrieval_service(session)
    try:
        values = payload.model_dump()
        values["strategy"] = RetrievalStrategy.KEYWORD
        result = await service.search(workspace_id, **values)
        return RetrievalSearchResponse.model_validate(result, from_attributes=True)
    finally:
        await service.close()


@router.post("/hybrid", response_model=RetrievalSearchResponse)
async def hybrid_search(
    workspace_id: UUID,
    payload: RetrievalSearchRequest,
    session: DatabaseSession,
) -> RetrievalSearchResponse:
    service = _retrieval_service(session)
    try:
        values = payload.model_dump()
        values["strategy"] = RetrievalStrategy.HYBRID
        result = await service.search(workspace_id, **values)
        return RetrievalSearchResponse.model_validate(result, from_attributes=True)
    finally:
        await service.close()


@router.post("/semantic", response_model=SemanticSearchResponse)
async def semantic_search(
    workspace_id: UUID,
    payload: SemanticSearchRequest,
    session: DatabaseSession,
) -> SemanticSearchResponse:
    service = _service(session)
    try:
        result = await service.search(workspace_id, **payload.model_dump())
        return SemanticSearchResponse.model_validate(result, from_attributes=True)
    finally:
        await service.close()


@router.post("/debug", response_model=RetrievalDebugResponse)
async def debug_search(
    workspace_id: UUID,
    payload: RetrievalDebugRequest,
    session: DatabaseSession,
) -> RetrievalDebugResponse:
    if not get_settings().enable_debug_endpoints:
        raise DebugEndpointDisabledError
    service = _retrieval_service(session)
    try:
        values = payload.model_dump()
        alpha = values.pop("alpha")
        result = await service.search(
            workspace_id,
            **values,
            alpha_override=alpha,
        )
        return RetrievalDebugResponse.model_validate(result, from_attributes=True)
    finally:
        await service.close()


@router.post("/compare", response_model=RetrievalCompareResponse)
async def compare_search(
    workspace_id: UUID,
    payload: RetrievalSearchRequest,
    session: DatabaseSession,
) -> RetrievalCompareResponse:
    if not get_settings().enable_debug_endpoints:
        raise DebugEndpointDisabledError
    service = _retrieval_service(session)
    try:
        comparisons = []
        result_sets: dict[str, set[UUID]] = {}
        values = payload.model_dump(exclude={"strategy"})
        for strategy in RetrievalStrategy:
            result = await service.search(workspace_id, strategy=strategy, **values)
            ids = {item.chunk_id for item in result.results}
            result_sets[strategy.value] = ids
            comparisons.append(
                {
                    "strategy": strategy.value,
                    "duration_ms": result.duration_ms,
                    "result_count": result.result_count,
                    "top_result_ids": [item.chunk_id for item in result.results],
                    "results": result.results,
                }
            )
        overlap = {
            f"{left}:{right}": len(result_sets[left] & result_sets[right])
            for index, left in enumerate(result_sets)
            for right in list(result_sets)[index + 1 :]
        }
        return RetrievalCompareResponse(
            query=payload.query,
            comparisons=comparisons,
            overlap=overlap,
        )
    finally:
        await service.close()
