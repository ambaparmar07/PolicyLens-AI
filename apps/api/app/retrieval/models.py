from dataclasses import dataclass, field, replace
from enum import StrEnum
from uuid import UUID


class RetrievalStrategy(StrEnum):
    SEMANTIC = "semantic"
    KEYWORD = "keyword"
    HYBRID = "hybrid"
    HYBRID_RERANKED = "hybrid_reranked"


class QueryClassification(StrEnum):
    CONCEPTUAL = "conceptual"
    EXACT_IDENTIFIER = "exact_identifier"
    ERROR_CODE = "error_code"
    POLICY_CODE = "policy_code"
    MIXED = "mixed"


class EvidenceStatus(StrEnum):
    SUFFICIENT = "sufficient"
    WEAK = "weak"
    INSUFFICIENT = "insufficient"
    CONFLICTING = "conflicting"


@dataclass(slots=True)
class RetrievedChunk:
    chunk_id: UUID
    document_id: UUID
    workspace_id: UUID
    document_title: str
    original_filename: str
    chunk_index: int
    text: str
    section_title: str | None
    page_start: int | None
    page_end: int | None
    token_count: int
    content_hash: str
    retrieval_method: str
    initial_rank: int
    final_rank: int
    semantic_distance: float | None = None
    keyword_score: float | None = None
    hybrid_score: float | None = None
    reranker_score: float | None = None
    relevance_score: float | None = None
    exact_term_matches: list[str] = field(default_factory=list)

    def copy(self, **changes: object) -> "RetrievedChunk":
        return replace(self, **changes)
