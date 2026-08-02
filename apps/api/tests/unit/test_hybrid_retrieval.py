from uuid import uuid4

import pytest

from app.query_rewrite.providers import RuleBasedQueryRewriter
from app.reranking.deterministic import DeterministicReranker
from app.retrieval.fusion import map_fusion_type
from app.retrieval.models import EvidenceStatus, QueryClassification, RetrievedChunk
from app.retrieval.quality import (
    RelevanceClass,
    apply_diversity,
    assess_relevance,
    classify_evidence,
    deduplicate_candidates,
    detect_conflicts,
    exact_match_indicators,
    possible_conflicts,
)
from app.retrieval.query_analysis import analyze_query, choose_alpha


def chunk(
    text: str,
    rank: int,
    *,
    document_id: object | None = None,
    index: int = 0,
    content_hash: str | None = None,
) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=uuid4(),
        document_id=document_id or uuid4(),
        workspace_id=uuid4(),
        document_title="Policy",
        original_filename="policy.txt",
        chunk_index=index,
        text=text,
        section_title="Entitlement",
        page_start=1,
        page_end=1,
        token_count=10,
        content_hash=content_hash or str(uuid4()),
        retrieval_method="hybrid",
        initial_rank=rank,
        final_rank=rank,
        relevance_score=0.6,
    )


@pytest.mark.parametrize(
    ("query", "classification"),
    [
        ("How much annual leave is provided?", QueryClassification.CONCEPTUAL),
        ("HR-LEAVE-001", QueryClassification.POLICY_CODE),
        ("Section 12.3", QueryClassification.EXACT_IDENTIFIER),
        ("HTTP 429", QueryClassification.ERROR_CODE),
        ("Gateway-X200", QueryClassification.EXACT_IDENTIFIER),
    ],
)
def test_query_classification(query: str, classification: QueryClassification) -> None:
    assert analyze_query(query).classification is classification


def test_alpha_and_fusion_mapping() -> None:
    assert choose_alpha(analyze_query("employee vacation rules"), 0.6) == 0.7
    assert choose_alpha(analyze_query("SEC-IR-004"), 0.6) == 0.2
    assert map_fusion_type("relative_score") == "relativeScoreFusion"
    assert map_fusion_type("ranked") == "rankedFusion"
    with pytest.raises(ValueError):
        map_fusion_type("unknown")


@pytest.mark.asyncio
async def test_rule_rewriter_preserves_identifiers_and_removes_filler() -> None:
    rewritten = await RuleBasedQueryRewriter().rewrite(
        "Can you please tell me what the rules are for workers taking vacation HR-LEAVE-001?"
    )
    assert "HR-LEAVE-001" in rewritten
    assert "employees" in rewritten
    assert "annual leave" in rewritten
    assert "please" not in rewritten.casefold()


def test_exact_match_indicators() -> None:
    analysis = analyze_query('"Section 12.3" SEC-IR-004 HTTP 429 Gateway-X200')
    indicators = exact_match_indicators(
        analysis,
        text=("Section 12.3 uses SEC-IR-004. Gateway-X200 may return HTTP 429."),
        filename="security-policy.txt",
    )
    assert {"quoted_phrase", "policy_code", "error_code", "model_number"} <= set(indicators)


def test_deduplication_and_diversity() -> None:
    document = uuid4()
    first = chunk("same", 1, document_id=document, content_hash="same")
    duplicate = first.copy(initial_rank=3)
    equivalent = chunk("same", 2, document_id=document, content_hash="same")
    other = chunk("other", 4, document_id=document, index=2)
    deduplicated = deduplicate_candidates([duplicate, equivalent, first, other])
    assert [item.chunk_id for item in deduplicated] == [first.chunk_id, other.chunk_id]
    diversified = apply_diversity(
        deduplicated,
        limit=5,
        max_per_document=1,
        max_adjacent_chunks=1,
    )
    assert len(diversified) == 1


@pytest.mark.asyncio
async def test_deterministic_reranker_orders_exact_terms_first() -> None:
    candidates = [
        chunk("General security guidance.", 1),
        chunk("HTTP 429 means too many requests.", 2),
    ]
    ranked = await DeterministicReranker().rerank("HTTP 429", candidates, 2)
    assert "HTTP 429" in ranked[0].text
    assert ranked[0].final_rank == 1


def test_evidence_and_conflict_heuristics() -> None:
    first = chunk("Employees receive 20 days.", 1)
    first.reranker_score = 0.8
    second = chunk("Employees receive 25 days.", 2)
    second.reranker_score = 0.3
    conflicts = possible_conflicts([first, second])
    assert {str(first.chunk_id), str(second.chunk_id)} == set(conflicts)
    assert (
        classify_evidence(
            [first, second],
            conflicts,
            min_reranker_score=0.2,
            min_result_count=1,
            min_score_gap=0.1,
            min_relevance_score=0.2,
        )
        is EvidenceStatus.CONFLICTING
    )


def test_unrelated_numbers_do_not_create_leave_conflict() -> None:
    leave = chunk("Full-time employees receive 24 paid annual leave days per year.", 1)
    travel = chunk("Expense reports must be submitted within 10 calendar days.", 2)
    security = chunk("Relevant security logs must be retained for 365 days.", 3)
    result = detect_conflicts(
        "How many annual leave days do full-time employees receive?",
        [leave, travel, security],
    )
    assert result.chunk_ids == ()


def test_aligned_leave_values_create_conflict() -> None:
    first = chunk("Full-time employees receive 24 paid annual leave days per year.", 1)
    second = chunk("Full-time employees receive 18 paid annual leave days per year.", 2)
    result = detect_conflicts(
        "How many annual leave days do full-time employees receive?", [first, second]
    )
    assert set(result.chunk_ids) == {str(first.chunk_id), str(second.chunk_id)}
    assert "annual_leave_entitlement" in result.reasons[0]


def test_incompatible_http_evidence_is_irrelevant_to_leave_question() -> None:
    candidate = chunk("HTTP 429 means too many requests.", 1)
    candidate.reranker_score = 0.99
    assessment = assess_relevance("How many annual leave days are provided?", candidate)
    assert assessment.classification is RelevanceClass.IRRELEVANT
