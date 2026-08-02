import time
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    InvalidSearchLimitError,
    SearchQueryEmptyError,
    SearchQueryTooLongError,
    WorkspaceDocumentMismatchError,
)
from app.embeddings.base import EmbeddingProvider
from app.models.document import DocumentStatus
from app.repositories.document import DocumentRepository
from app.repositories.workspace import WorkspaceRepository
from app.retrieval.scoring import distance_to_relevance
from app.vectorstore.models import VectorSearchHit
from app.vectorstore.weaviate import WeaviateRepository


@dataclass(frozen=True, slots=True)
class SearchResult:
    query: str
    embedding_model: str
    result_count: int
    search_duration_ms: float
    results: list[dict[str, object]]
    query_token_count: int
    filter_details: dict[str, object]
    selected_collection: str
    candidate_count: int


class SemanticRetrievalService:
    def __init__(
        self,
        session: AsyncSession,
        provider: EmbeddingProvider,
        vector_store: WeaviateRepository,
        settings: Settings,
    ) -> None:
        self._session = session
        self._provider = provider
        self._vectors = vector_store
        self._settings = settings

    async def search(
        self,
        workspace_id: UUID,
        *,
        query: str,
        limit: int | None,
        document_ids: list[UUID],
        minimum_score: float | None,
    ) -> SearchResult:
        normalized_query = query.strip()
        if not normalized_query:
            raise SearchQueryEmptyError
        if len(normalized_query) > self._settings.search_max_query_characters:
            raise SearchQueryTooLongError(self._settings.search_max_query_characters)
        resolved_limit = limit or self._settings.search_default_limit
        if not 1 <= resolved_limit <= self._settings.search_max_limit:
            raise InvalidSearchLimitError(self._settings.search_max_limit)
        if await WorkspaceRepository(self._session).get_by_id(workspace_id) is None:
            from app.core.exceptions import WorkspaceNotFoundError

            raise WorkspaceNotFoundError
        documents = DocumentRepository(self._session)
        for document_id in document_ids:
            document = await documents.get_by_id(document_id)
            if document is None or document.workspace_id != workspace_id:
                raise WorkspaceDocumentMismatchError
        await self._vectors.ensure_collection()
        started = time.perf_counter()
        vector = await self._provider.embed_query(normalized_query)
        hits = await self._vectors.semantic_search(
            vector=vector,
            workspace_id=workspace_id,
            document_ids=document_ids,
            limit=resolved_limit,
            maximum_distance=self._settings.search_max_distance,
        )
        active_hits = await self._active_hits(hits, workspace_id)
        mapped = []
        for hit in active_hits:
            score = distance_to_relevance(hit.distance or 0.0)
            if minimum_score is not None and score < minimum_score:
                continue
            mapped.append(self._map_hit(hit, len(mapped) + 1, score))
        duration = round((time.perf_counter() - started) * 1000, 2)
        return SearchResult(
            query=normalized_query,
            embedding_model=self._provider.model_name,
            result_count=len(mapped),
            search_duration_ms=duration,
            results=mapped,
            query_token_count=len(normalized_query.split()),
            filter_details={
                "workspace_id": str(workspace_id),
                "document_ids": [str(item) for item in document_ids],
                "maximum_distance": self._settings.search_max_distance,
            },
            selected_collection=self._vectors.collection_name,
            candidate_count=len(hits),
        )

    async def close(self) -> None:
        await self._vectors.close()

    async def _active_hits(
        self,
        hits: list[VectorSearchHit],
        workspace_id: UUID,
    ) -> list[VectorSearchHit]:
        repository = DocumentRepository(self._session)
        active: list[VectorSearchHit] = []
        for hit in hits:
            document = await repository.get_by_id(hit.document_id)
            if (
                document is not None
                and document.workspace_id == workspace_id
                and document.status is not DocumentStatus.DELETED
            ):
                active.append(hit)
        return active

    @staticmethod
    def _map_hit(
        hit: VectorSearchHit,
        rank: int,
        relevance_score: float,
    ) -> dict[str, object]:
        return {
            "rank": rank,
            "chunk_id": hit.chunk_id,
            "document_id": hit.document_id,
            "document_title": hit.document_title,
            "original_filename": hit.original_filename,
            "chunk_index": hit.chunk_index,
            "text": hit.text,
            "section_title": hit.section_title,
            "page_start": hit.page_start,
            "page_end": hit.page_end,
            "token_count": hit.token_count,
            "distance": hit.distance or 0.0,
            "relevance_score": relevance_score,
            "content_hash": hit.content_hash,
            "retrieval_method": "semantic",
        }
