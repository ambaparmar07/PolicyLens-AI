from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from statistics import fmean

VALUE_PATTERN = re.compile(r"\b\d+(?:[.,]\d+)?(?:\s*(?:%|days?|hours?|years?))?\b", re.I)
DATE_PATTERN = re.compile(r"\b(?:\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|\d{4}-\d{2}-\d{2})\b")
IDENTIFIER_PATTERN = re.compile(r"\b[A-Z]{2,}(?:-[A-Z0-9]+)+\b")
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9'-]*")


def hit_at_k(relevant: Sequence[bool], k: int) -> float:
    return float(any(relevant[:k]))


def recall_at_k(relevant: Sequence[bool], total_relevant: int, k: int) -> float:
    if total_relevant <= 0:
        return 1.0
    return min(sum(relevant[:k]) / total_relevant, 1.0)


def reciprocal_rank(relevant: Sequence[bool]) -> float:
    return next((1.0 / rank for rank, value in enumerate(relevant, 1) if value), 0.0)


def ndcg_at_k(relevant: Sequence[bool], total_relevant: int, k: int) -> float:
    """Binary-relevance NDCG using log2 rank discount and an ideal binary ranking."""
    dcg = sum(
        (1.0 / math.log2(rank + 1)) if value else 0.0 for rank, value in enumerate(relevant[:k], 1)
    )
    ideal_count = min(max(total_relevant, 0), k)
    if ideal_count == 0:
        return 1.0
    ideal = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_count + 1))
    return dcg / ideal


def percentile(values: Sequence[float], percent: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    position = (len(ordered) - 1) * percent
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def mean(values: Iterable[float]) -> float:
    items = list(values)
    return fmean(items) if items else 0.0


def substring_coverage(text: str, expected: Sequence[str]) -> float:
    if not expected:
        return 1.0
    lowered = text.casefold()
    text_tokens = {token.casefold() for token in TOKEN_PATTERN.findall(text)}
    matched = sum(
        item.casefold() in lowered
        or {
            token.casefold()
            for token in TOKEN_PATTERN.findall(item)
        }.issubset(text_tokens)
        for item in expected
    )
    return matched / len(expected)


def forbidden_violation(text: str, forbidden: Sequence[str]) -> float:
    if not forbidden:
        return 0.0
    lowered = text.casefold()
    return sum(item.casefold() in lowered for item in forbidden) / len(forbidden)


def deterministic_groundedness(claim: str, evidence: str) -> dict[str, float]:
    claim_tokens = {item.casefold() for item in TOKEN_PATTERN.findall(claim)}
    evidence_tokens = {item.casefold() for item in TOKEN_PATTERN.findall(evidence)}
    overlap = len(claim_tokens & evidence_tokens) / max(len(claim_tokens), 1)

    def covered(pattern: re.Pattern[str]) -> float:
        expected = {item.casefold() for item in pattern.findall(claim)}
        actual = {item.casefold() for item in pattern.findall(evidence)}
        return len(expected & actual) / max(len(expected), 1) if expected else 1.0

    return {
        "claim_evidence_token_overlap": overlap,
        "number_overlap": covered(VALUE_PATTERN),
        "date_overlap": covered(DATE_PATTERN),
        "identifier_overlap": covered(IDENTIFIER_PATTERN),
    }


def citation_metrics(
    *,
    answer: str,
    claims: Sequence[dict[str, object]],
    citations: Sequence[dict[str, object]],
    expected_documents: Sequence[str] = (),
    expected_sections: Sequence[str] = (),
    expected_pages: Sequence[int] = (),
    expected_terms: Sequence[str] = (),
) -> dict[str, float]:
    citation_by_id = {str(item.get("citation_id")): item for item in citations}
    used = [
        str(citation_id)
        for claim in claims
        for citation_id in claim.get("citation_ids", [])  # type: ignore[union-attr]
    ]
    unknown = [item for item in used if item not in citation_by_id]
    markers = set(re.findall(r"\[(C[1-9]\d*)\]", answer))
    unique_used = set(used)
    cited_documents = {str(item.get("document_title", "")).casefold() for item in citations}
    cited_sections = {str(item.get("section_title", "")).casefold() for item in citations}
    cited_pages = {
        page
        for item in citations
        for page in (item.get("page_start"), item.get("page_end"))
        if isinstance(page, int)
    }
    precision_hits = 0
    for item in citations:
        evidence = str(item.get("quoted_text", "")).casefold()
        if not expected_terms or any(term.casefold() in evidence for term in expected_terms):
            precision_hits += 1
    return {
        "citation_validity": 1.0 - len(unknown) / max(len(used), 1),
        "unknown_citation_rate": len(unknown) / max(len(used), 1),
        "claim_citation_coverage": (
            sum(bool(item.get("citation_ids")) for item in claims) / max(len(claims), 1)
            if claims
            else 1.0
        ),
        "inline_marker_coverage": len(markers & unique_used) / max(len(unique_used), 1),
        "citation_precision_heuristic": precision_hits / max(len(citations), 1),
        "citation_document_accuracy": substring_set_accuracy(cited_documents, expected_documents),
        "citation_section_accuracy": substring_set_accuracy(cited_sections, expected_sections),
        "citation_page_accuracy": (
            len(cited_pages & set(expected_pages)) / len(set(expected_pages))
            if expected_pages
            else 1.0
        ),
        "citation_source_diversity": float(len(cited_documents)),
        "orphan_citation_rate": (
            len(set(citation_by_id) - unique_used) / max(len(citation_by_id), 1)
        ),
    }


def substring_set_accuracy(actual: set[str], expected: Sequence[str]) -> float:
    if not expected:
        return 1.0
    return sum(
        any(item.casefold() in candidate for candidate in actual) for item in expected
    ) / len(expected)
