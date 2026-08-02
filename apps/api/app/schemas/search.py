from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.retrieval.models import RetrievalStrategy


class SemanticSearchRequest(BaseModel):
    query: str
    limit: int | None = None
    document_ids: list[UUID] = Field(default_factory=list)
    minimum_score: float | None = Field(default=None, ge=0, le=1)


class SemanticSearchResult(BaseModel):
    rank: int
    chunk_id: UUID
    document_id: UUID
    document_title: str
    original_filename: str
    chunk_index: int
    text: str
    section_title: str | None
    page_start: int | None
    page_end: int | None
    token_count: int
    distance: float
    relevance_score: float
    content_hash: str
    retrieval_method: str = "semantic"


class SemanticSearchResponse(BaseModel):
    query: str
    embedding_model: str
    result_count: int
    search_duration_ms: float
    results: list[SemanticSearchResult]


class SearchDebugResponse(SemanticSearchResponse):
    query_token_count: int
    filter_details: dict[str, object]
    selected_collection: str
    candidate_count: int


class RetrievalSearchRequest(BaseModel):
    query: str
    strategy: RetrievalStrategy = RetrievalStrategy.HYBRID_RERANKED
    limit: int | None = None
    document_ids: list[UUID] = Field(default_factory=list)
    rewrite_query: bool | None = None


class RetrievalDebugRequest(RetrievalSearchRequest):
    alpha: float | None = Field(default=None, ge=0, le=1)


class RetrievalResultResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    initial_rank: int
    final_rank: int
    chunk_id: UUID
    document_id: UUID
    document_title: str
    original_filename: str
    section_title: str | None
    page_start: int | None
    page_end: int | None
    chunk_index: int
    token_count: int
    text: str
    content_hash: str
    retrieval_method: str
    semantic_distance: float | None
    keyword_score: float | None
    hybrid_score: float | None
    reranker_score: float | None
    relevance_score: float | None
    exact_term_matches: list[str]


class RetrievalSearchResponse(BaseModel):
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
    results: list[RetrievalResultResponse]


class RetrievalDebugResponse(RetrievalSearchResponse):
    debug: dict[str, object]


class StrategyComparison(BaseModel):
    strategy: str
    duration_ms: float
    result_count: int
    top_result_ids: list[UUID]
    results: list[RetrievalResultResponse]


class RetrievalCompareResponse(BaseModel):
    query: str
    comparisons: list[StrategyComparison]
    overlap: dict[str, int]
