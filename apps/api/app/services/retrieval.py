import time
from dataclasses import dataclass
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.exceptions import (
    InvalidSearchLimitError,
    SearchQueryEmptyError,
    SearchQueryTooLongError,
    WorkspaceDocumentMismatchError,
    WorkspaceNotFoundError,
)
from app.embeddings.base import EmbeddingProvider
from app.models.document import DocumentStatus
from app.query_rewrite.base import QueryRewriteProvider
from app.repositories.document import DocumentRepository
from app.repositories.workspace import WorkspaceRepository
from app.reranking.base import Reranker
from app.retrieval.fusion import map_fusion_type
from app.retrieval.metrics import retrieval_metrics
from app.retrieval.models import EvidenceStatus, RetrievalStrategy, RetrievedChunk
from app.retrieval.quality import (
    RelevanceClass,
    apply_diversity,
    assess_relevance,
    classify_evidence,
    deduplicate_candidates,
    detect_conflicts,
    exact_match_indicators,
)
from app.retrieval.query_analysis import QueryAnalysis, analyze_query, choose_alpha
from app.retrieval.scoring import distance_to_relevance
from app.vectorstore.models import VectorSearchHit
from app.vectorstore.weaviate import WeaviateRepository

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class RetrievalResponse:
    original_query: str
    search_query: str
    query_rewritten: bool
    query_classification: str
    strategy: str
    evidence_status: str
    conflicting_chunk_ids: list[str]
    candidate_count: int
    result_count: int
    duration_ms: float
    results: list[RetrievedChunk]
    supporting_results: list[RetrievedChunk]
    debug: dict[str, object]


class RetrievalService:
    def __init__(
        self,
        session: AsyncSession,
        embeddings: EmbeddingProvider,
        vector_store: WeaviateRepository,
        rewriter: QueryRewriteProvider,
        reranker: Reranker,
        settings: Settings,
    ) -> None:
        self._session = session
        self._embeddings = embeddings
        self._vectors = vector_store
        self._rewriter = rewriter
        self._reranker = reranker
        self._settings = settings

    async def search(
        self,
        workspace_id: UUID,
        *,
        query: str,
        strategy: RetrievalStrategy,
        limit: int | None,
        document_ids: list[UUID],
        rewrite_query: bool | None = None,
        alpha_override: float | None = None,
    ) -> RetrievalResponse:
        started = time.perf_counter()
        original_query = self._validate_query(query)
        resolved_limit = self._validate_limit(limit)
        await self._validate_scope(workspace_id, document_ids)
        analysis = analyze_query(original_query)
        search_query, rewritten, rewrite_ms, rewrite_warning = await self._rewrite(
            original_query,
            analysis,
            rewrite_query,
        )
        alpha = (
            alpha_override
            if alpha_override is not None
            else choose_alpha(analysis, self._settings.hybrid_alpha)
        )
        if not 0 <= alpha <= 1:
            raise ValueError("Hybrid alpha must be between 0 and 1")
        fusion = map_fusion_type(self._settings.hybrid_fusion_type)
        candidate_limit = min(
            max(self._settings.retrieval_candidate_limit, resolved_limit),
            self._settings.retrieval_max_candidate_limit,
        )
        retrieval_started = time.perf_counter()
        hits = await self._retrieve(
            strategy,
            search_query,
            workspace_id,
            document_ids,
            candidate_limit,
            alpha,
            fusion,
        )
        active_hits = await self._active_hits(hits, workspace_id)
        candidates = deduplicate_candidates(
            [
                self._map_hit(hit, rank, strategy, analysis)
                for rank, hit in enumerate(active_hits, start=1)
            ]
        )
        retrieval_ms = self._elapsed(retrieval_started)
        rerank_ms = 0.0
        reranking_status = "not_requested"
        rerank_warning: str | None = None
        if strategy is RetrievalStrategy.HYBRID_RERANKED and self._settings.reranker_enabled:
            rerank_started = time.perf_counter()
            try:
                candidates = await self._reranker.rerank(
                    search_query,
                    candidates,
                    min(
                        self._settings.reranker_top_n,
                        candidate_limit,
                    ),
                )
                reranking_status = "completed"
            except Exception:
                retrieval_metrics.record("reranker_failure")
                reranking_status = "degraded"
                rerank_warning = "Reranking failed; hybrid order was preserved"
                logger.exception(
                    "retrieval_reranking_failed",
                    provider=type(self._reranker).__name__,
                )
                if self._settings.reranker_strict_failure:
                    raise
            rerank_ms = self._elapsed(rerank_started)
        results = apply_diversity(
            candidates,
            limit=resolved_limit,
            max_per_document=self._settings.retrieval_max_results_per_document,
            max_adjacent_chunks=self._settings.retrieval_max_adjacent_chunks,
        )
        assessments = [assess_relevance(original_query, item) for item in results]
        supporting = [
            item
            for item, assessment in zip(results, assessments, strict=True)
            if assessment.classification is RelevanceClass.DIRECTLY_RELEVANT
        ]
        conflict_detection = detect_conflicts(
            original_query,
            supporting,
            minimum_topic_alignment=self._settings.conflict_min_topic_alignment,
        )
        conflicts = list(conflict_detection.chunk_ids)
        evidence = classify_evidence(
            supporting,
            conflicts,
            min_reranker_score=self._settings.evidence_min_reranker_score,
            min_result_count=self._settings.evidence_min_result_count,
            min_score_gap=self._settings.evidence_min_score_gap,
            min_relevance_score=self._settings.evidence_min_relevance_score,
            exact_match_bonus=self._settings.evidence_exact_match_bonus,
            direct_relevance_confirmed=bool(supporting),
        )
        duration = self._elapsed(started)
        if not results:
            retrieval_metrics.record("zero_result")
        if evidence in {EvidenceStatus.WEAK, EvidenceStatus.INSUFFICIENT}:
            retrieval_metrics.record("weak_evidence")
        retrieval_metrics.record(f"{strategy.value}_search", duration_ms=retrieval_ms)
        logger.info(
            "retrieval_completed",
            strategy=strategy.value,
            query_classification=analysis.classification.value,
            query_rewritten=rewritten,
            alpha=alpha,
            candidate_count=len(candidates),
            result_count=len(results),
            top_chunk_ids=[str(item.chunk_id) for item in results[:3]],
            top_document_ids=[str(item.document_id) for item in results[:3]],
            reranker_model=self._reranker.model_name,
            evidence_status=evidence.value,
            duration_ms=duration,
        )
        return RetrievalResponse(
            original_query=original_query,
            search_query=search_query,
            query_rewritten=rewritten,
            query_classification=analysis.classification.value,
            strategy=strategy.value,
            evidence_status=evidence.value,
            conflicting_chunk_ids=conflicts,
            candidate_count=len(candidates),
            result_count=len(results),
            duration_ms=duration,
            results=results,
            supporting_results=supporting,
            debug={
                "chosen_alpha": alpha,
                "fusion_strategy": self._settings.hybrid_fusion_type,
                "candidate_limit": candidate_limit,
                "embedding_model": self._embeddings.model_name,
                "reranker_model": self._reranker.model_name,
                "reranking_status": reranking_status,
                "rewrite_provider": self._rewriter.model_name,
                "rewrite_prompt_version": self._settings.query_rewrite_prompt_version,
                "rewrite_warning": rewrite_warning,
                "rerank_warning": rerank_warning,
                "rewrite_latency_ms": rewrite_ms,
                "retrieval_latency_ms": retrieval_ms,
                "reranking_latency_ms": rerank_ms,
                "evidence_relevance": [
                    {
                        "chunk_id": item.chunk_id,
                        "classification": item.classification.value,
                        "query_term_coverage": item.query_term_coverage,
                        "matched_attributes": list(item.matched_attributes),
                        "expected_type": item.expected_type,
                        "answer_type_compatible": item.answer_type_compatible,
                        "reason": item.reason,
                    }
                    for item in assessments
                ],
                "conflict_reasons": list(conflict_detection.reasons),
                "conflict_candidates": [
                    {
                        "subject": item.subject,
                        "attribute": item.attribute,
                        "entity": item.entity,
                        "value": item.value,
                        "unit": item.normalized_unit,
                        "source_chunk_id": item.source_chunk_id,
                        "relevance": item.relevance,
                    }
                    for item in conflict_detection.candidates
                ],
                "thresholds": {
                    "min_reranker_score": self._settings.evidence_min_reranker_score,
                    "min_result_count": self._settings.evidence_min_result_count,
                    "min_score_gap": self._settings.evidence_min_score_gap,
                    "min_relevance_score": self._settings.evidence_min_relevance_score,
                    "conflict_min_topic_alignment": (
                        self._settings.conflict_min_topic_alignment
                    ),
                },
            },
        )

    async def close(self) -> None:
        await self._vectors.close()

    async def _retrieve(
        self,
        strategy: RetrievalStrategy,
        query: str,
        workspace_id: UUID,
        document_ids: list[UUID],
        limit: int,
        alpha: float,
        fusion: str,
    ) -> list[VectorSearchHit]:
        await self._vectors.ensure_collection()
        if strategy is RetrievalStrategy.KEYWORD:
            return await self._vectors.keyword_search(
                query_text=query,
                workspace_id=workspace_id,
                document_ids=document_ids,
                limit=limit,
            )
        vector = await self._embeddings.embed_query(query)
        if strategy is RetrievalStrategy.SEMANTIC:
            return await self._vectors.semantic_search(
                vector=vector,
                workspace_id=workspace_id,
                document_ids=document_ids,
                limit=limit,
                maximum_distance=self._settings.search_max_distance,
            )
        return await self._vectors.hybrid_search(
            query_text=query,
            vector=vector,
            workspace_id=workspace_id,
            document_ids=document_ids,
            limit=limit,
            alpha=alpha,
            fusion_type=fusion,
        )

    async def _rewrite(
        self,
        query: str,
        analysis: QueryAnalysis,
        requested: bool | None,
    ) -> tuple[str, bool, float, str | None]:
        enabled = self._settings.query_rewrite_enabled if requested is None else requested
        if not enabled or len(query) < self._settings.query_rewrite_min_query_length:
            return query, False, 0.0, None
        started = time.perf_counter()
        try:
            rewritten = (await self._rewriter.rewrite(query)).strip()
            if not rewritten:
                raise ValueError("empty rewritten query")
            lowered = rewritten.casefold()
            if any(value.casefold() not in lowered for value in analysis.exact_identifiers):
                raise ValueError("rewritten query removed an exact identifier")
            retrieval_metrics.record("query_rewrite_used")
            return rewritten, rewritten != query, self._elapsed(started), None
        except Exception:
            logger.warning("query_rewrite_failed", provider=self._rewriter.model_name)
            return query, False, self._elapsed(started), "Query rewrite failed; original used"

    def _validate_query(self, query: str) -> str:
        normalized = query.strip()
        if not normalized:
            raise SearchQueryEmptyError
        if len(normalized) > self._settings.search_max_query_characters:
            raise SearchQueryTooLongError(self._settings.search_max_query_characters)
        return normalized

    def _validate_limit(self, limit: int | None) -> int:
        resolved = limit or self._settings.retrieval_final_limit
        if not 1 <= resolved <= self._settings.hybrid_max_limit:
            raise InvalidSearchLimitError(self._settings.hybrid_max_limit)
        return resolved

    async def _validate_scope(
        self,
        workspace_id: UUID,
        document_ids: list[UUID],
    ) -> None:
        if await WorkspaceRepository(self._session).get_by_id(workspace_id) is None:
            raise WorkspaceNotFoundError
        documents = DocumentRepository(self._session)
        for document_id in document_ids:
            document = await documents.get_by_id(document_id)
            if document is None or document.workspace_id != workspace_id:
                raise WorkspaceDocumentMismatchError

    async def _active_hits(
        self,
        hits: list[VectorSearchHit],
        workspace_id: UUID,
    ) -> list[VectorSearchHit]:
        documents = DocumentRepository(self._session)
        active: list[VectorSearchHit] = []
        for hit in hits:
            document = await documents.get_by_id(hit.document_id)
            if (
                document
                and document.workspace_id == workspace_id
                and document.status in (DocumentStatus.SEARCHABLE, DocumentStatus.READY)
            ):
                active.append(hit)
        return active


    @staticmethod
    def _map_hit(
        hit: VectorSearchHit,
        rank: int,
        strategy: RetrievalStrategy,
        analysis: QueryAnalysis,
    ) -> RetrievedChunk:
        relevance = (
            distance_to_relevance(hit.distance)
            if hit.distance is not None
            else hit.hybrid_score or hit.keyword_score
        )
        return RetrievedChunk(
            chunk_id=hit.chunk_id,
            document_id=hit.document_id,
            workspace_id=hit.workspace_id,
            document_title=hit.document_title,
            original_filename=hit.original_filename,
            chunk_index=hit.chunk_index,
            text=hit.text,
            section_title=hit.section_title,
            page_start=hit.page_start,
            page_end=hit.page_end,
            token_count=hit.token_count,
            content_hash=hit.content_hash,
            retrieval_method=strategy.value,
            initial_rank=rank,
            final_rank=rank,
            semantic_distance=hit.distance,
            keyword_score=hit.keyword_score,
            hybrid_score=hit.hybrid_score,
            relevance_score=relevance,
            exact_term_matches=exact_match_indicators(
                analysis,
                text=hit.text,
                filename=hit.original_filename,
            ),
        )

    @staticmethod
    def _elapsed(started: float) -> float:
        return round((time.perf_counter() - started) * 1000, 2)
