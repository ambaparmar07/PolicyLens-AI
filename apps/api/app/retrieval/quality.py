import re
from collections import defaultdict
from dataclasses import dataclass
from enum import StrEnum

from app.answers.question_analysis import (
    ExpectedAnswerType,
    expected_answer_type,
    extract_attributes,
    extract_entities,
)
from app.retrieval.models import EvidenceStatus, RetrievedChunk
from app.retrieval.query_analysis import QueryAnalysis

NUMBER = re.compile(r"\b\d+(?:\.\d+)?(?:\s*(?:days?|hours?|%|dollars?))?\b", re.IGNORECASE)
CURRENCY_VALUE = re.compile(
    r"\b(?:INR|USD)\s*(?P<value>\d+(?:[,.]\d+)?)|\$(?P<dollar>\d+(?:[,.]\d+)?)",
    re.IGNORECASE,
)
DURATION_VALUE = re.compile(
    r"\b(?P<value>\d+(?:[,.]\d+)?)(?:\s+[A-Za-z-]+){0,4}\s+"
    r"(?P<unit>days?|hours?|minutes?|weeks?|months?|years?)\b",
    re.IGNORECASE,
)
CONFLICT_TERM = re.compile(r"[a-z][a-z-]{2,}", re.IGNORECASE)
CONFLICT_STOP_WORDS = {
    "and",
    "are",
    "for",
    "from",
    "policy",
    "section",
    "the",
    "this",
    "with",
}

TERM = re.compile(r"[A-Za-z][A-Za-z0-9'-]{1,}")
RELEVANCE_STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "company",
    "do",
    "does",
    "employees",
    "for",
    "how",
    "is",
    "many",
    "much",
    "of",
    "provided",
    "the",
    "to",
    "what",
    "when",
}


class RelevanceClass(StrEnum):
    DIRECTLY_RELEVANT = "directly_relevant"
    PARTIALLY_RELEVANT = "partially_relevant"
    CONTEXT_ONLY = "context_only"
    IRRELEVANT = "irrelevant"


@dataclass(frozen=True, slots=True)
class RelevanceAssessment:
    chunk_id: str
    classification: RelevanceClass
    query_term_coverage: float
    matched_attributes: tuple[str, ...]
    expected_type: str
    answer_type_compatible: bool
    reason: str


@dataclass(frozen=True, slots=True)
class ConflictCandidate:
    subject: str
    attribute: str
    entity: str
    value: str
    normalized_unit: str
    effective_date: str | None
    source_chunk_id: str
    relevance: float
    reason: str


@dataclass(frozen=True, slots=True)
class ConflictDetection:
    chunk_ids: tuple[str, ...]
    candidates: tuple[ConflictCandidate, ...]
    reasons: tuple[str, ...]


def exact_match_indicators(
    analysis: QueryAnalysis,
    *,
    text: str,
    filename: str,
) -> list[str]:
    searchable = f"{text}\n{filename}".casefold()
    matches: list[str] = []
    categories = (
        ("quoted_phrase", analysis.quoted_phrases),
        ("policy_code", analysis.policy_codes),
        ("section_number", analysis.section_numbers),
        ("error_code", analysis.error_codes),
        ("model_number", analysis.model_numbers),
        ("acronym", analysis.acronyms),
    )
    for label, values in categories:
        if any(value.casefold() in searchable for value in values):
            matches.append(label)
    if any(value.casefold() in filename.casefold() for value in analysis.exact_identifiers):
        matches.append("filename")
    return matches


def deduplicate_candidates(candidates: list[RetrievedChunk]) -> list[RetrievedChunk]:
    best_by_id: dict[object, RetrievedChunk] = {}
    seen_hashes: set[tuple[object, str]] = set()
    for candidate in sorted(candidates, key=lambda item: item.initial_rank):
        if candidate.chunk_id in best_by_id:
            continue
        hash_key = (candidate.document_id, candidate.content_hash)
        if hash_key in seen_hashes:
            continue
        best_by_id[candidate.chunk_id] = candidate
        seen_hashes.add(hash_key)
    return list(best_by_id.values())


def apply_diversity(
    candidates: list[RetrievedChunk],
    *,
    limit: int,
    max_per_document: int,
    max_adjacent_chunks: int,
) -> list[RetrievedChunk]:
    selected: list[RetrievedChunk] = []
    per_document: defaultdict[object, int] = defaultdict(int)
    adjacent: defaultdict[object, list[int]] = defaultdict(list)
    for candidate in candidates:
        if per_document[candidate.document_id] >= max_per_document:
            continue
        nearby = sum(
            abs(candidate.chunk_index - index) <= 1 for index in adjacent[candidate.document_id]
        )
        if nearby >= max_adjacent_chunks:
            continue
        selected.append(candidate.copy(final_rank=len(selected) + 1))
        per_document[candidate.document_id] += 1
        adjacent[candidate.document_id].append(candidate.chunk_index)
        if len(selected) == limit:
            break
    return selected


def assess_relevance(query: str, candidate: RetrievedChunk) -> RelevanceAssessment:
    query_attributes = extract_attributes(query)
    passage = f"{candidate.document_title} {candidate.section_title or ''} {candidate.text}"
    passage_attributes = extract_attributes(passage)
    query_entities = extract_entities(query)
    passage_entities = extract_entities(passage)
    matched_attributes = query_attributes & passage_attributes
    query_terms = _relevance_terms(query)
    passage_terms = _relevance_terms(passage)
    coverage = len(query_terms & passage_terms) / max(len(query_terms), 1)
    answer_type = expected_answer_type(query)
    compatible = _answer_type_compatible(answer_type, candidate.text)
    entity_compatible = (
        not query_entities or not passage_entities or bool(query_entities & passage_entities)
    )
    if candidate.exact_term_matches:
        classification = RelevanceClass.DIRECTLY_RELEVANT
        reason = "exact identifier matched"
    elif matched_attributes and compatible and entity_compatible:
        classification = RelevanceClass.DIRECTLY_RELEVANT
        reason = "requested policy attribute and answer type matched"
    elif not query_attributes and coverage >= 0.45 and compatible:
        classification = RelevanceClass.DIRECTLY_RELEVANT
        reason = "high query-term coverage and compatible answer type"
    elif matched_attributes and (coverage >= 0.15 or compatible):
        classification = RelevanceClass.PARTIALLY_RELEVANT
        reason = "policy attribute matched but evidence is incomplete"
    elif coverage >= 0.25:
        classification = RelevanceClass.CONTEXT_ONLY
        reason = "lexical context matched without the requested attribute"
    else:
        classification = RelevanceClass.IRRELEVANT
        reason = "requested subject or attribute did not match"
    return RelevanceAssessment(
        chunk_id=str(candidate.chunk_id),
        classification=classification,
        query_term_coverage=round(coverage, 4),
        matched_attributes=tuple(sorted(matched_attributes)),
        expected_type=answer_type.value,
        answer_type_compatible=compatible,
        reason=reason,
    )


def detect_conflicts(
    query: str,
    candidates: list[RetrievedChunk],
    *,
    minimum_topic_alignment: float = 0.35,
) -> ConflictDetection:
    relevant = {
        str(item.chunk_id): assessment
        for item in candidates[:10]
        if (assessment := assess_relevance(query, item)).classification
        is RelevanceClass.DIRECTLY_RELEVANT
    }
    claims: list[ConflictCandidate] = []
    query_attributes = extract_attributes(query)
    query_entities = extract_entities(query)
    for candidate in candidates[:10]:
        assessment = relevant.get(str(candidate.chunk_id))
        if assessment is None:
            continue
        for sentence in _sentences(candidate.text):
            attributes = extract_attributes(sentence) or extract_attributes(
                f"{candidate.section_title or ''} {candidate.document_title}"
            )
            aligned = attributes & query_attributes if query_attributes else attributes
            if query_attributes and not aligned:
                continue
            entities = extract_entities(sentence)
            if query_entities and entities and not query_entities & entities:
                continue
            for unit, values in _typed_values(sentence).items():
                for value in values:
                    claims.append(
                        ConflictCandidate(
                            subject=next(iter(sorted(aligned)), "query_subject"),
                            attribute=next(iter(sorted(aligned)), "requested_value"),
                            entity=next(iter(sorted(entities or query_entities)), "unspecified"),
                            value=value,
                            normalized_unit=unit,
                            effective_date=_effective_date(sentence),
                            source_chunk_id=str(candidate.chunk_id),
                            relevance=max(
                                assessment.query_term_coverage,
                                1.0 if aligned else 0.0,
                            ),
                            reason=assessment.reason,
                        )
                    )
    conflicting: set[str] = set()
    reasons: list[str] = []
    for index, left in enumerate(claims):
        for right in claims[index + 1 :]:
            if left.source_chunk_id == right.source_chunk_id:
                continue
            aligned = (
                left.attribute == right.attribute
                and left.normalized_unit == right.normalized_unit
                and _entities_compatible(left.entity, right.entity)
                and min(left.relevance, right.relevance) >= minimum_topic_alignment
            )
            versions_overlap = (
                not left.effective_date
                or not right.effective_date
                or left.effective_date == right.effective_date
            )
            if aligned and versions_overlap and left.value != right.value:
                conflicting.update((left.source_chunk_id, right.source_chunk_id))
                reasons.append(
                    f"{left.attribute}/{left.entity}/{left.normalized_unit}: "
                    f"{left.value} differs from {right.value}"
                )
    selected = tuple(item for item in claims if item.source_chunk_id in conflicting)
    return ConflictDetection(tuple(sorted(conflicting)), selected, tuple(dict.fromkeys(reasons)))


def possible_conflicts(candidates: list[RetrievedChunk], query: str = "") -> list[str]:
    if query:
        return list(detect_conflicts(query, candidates).chunk_ids)
    # Backwards-compatible query-free behavior for callers that only have passages.
    conflicts: set[str] = set()
    for index, left in enumerate(candidates[:5]):
        left_values = _typed_values(left.text)
        left_terms = _conflict_terms(left.text)
        for right in candidates[index + 1 : 5]:
            if left.document_id == right.document_id:
                continue
            shared_units = set(left_values) & set(_typed_values(right.text))
            disagrees = any(
                left_values[unit] != _typed_values(right.text)[unit] for unit in shared_units
            )
            overlap = len(left_terms & _conflict_terms(right.text)) / max(len(left_terms), 1)
            if disagrees and overlap >= minimum_topic_alignment_default():
                conflicts.update((str(left.chunk_id), str(right.chunk_id)))
    return sorted(conflicts)


def _typed_values(text: str) -> dict[str, set[str]]:
    values: defaultdict[str, set[str]] = defaultdict(set)
    normalized = text.replace("*", "")
    for match in CURRENCY_VALUE.finditer(normalized):
        value = match.group("value") or match.group("dollar")
        values["currency"].add(value.replace(",", ""))
    for match in DURATION_VALUE.finditer(normalized):
        values[match.group("unit").casefold().rstrip("s")].add(
            match.group("value").replace(",", "")
        )
    return dict(values)


def _answer_type_compatible(expected: ExpectedAnswerType, text: str) -> bool:
    lowered = text.casefold()
    if expected is ExpectedAnswerType.IDENTIFIER:
        return bool(re.search(r"\b[A-Z]{2,}(?:-[A-Z0-9]+)+\b", text))
    if expected is ExpectedAnswerType.CURRENCY_LIMIT:
        return "currency" in _typed_values(text)
    if expected is ExpectedAnswerType.NUMERIC_DURATION:
        return bool(set(_typed_values(text)) & {"minute", "hour", "day", "week", "month", "year"})
    if expected is ExpectedAnswerType.DEADLINE:
        return bool(
            set(_typed_values(text)) & {"minute", "hour", "day", "week", "month"}
            or any(term in lowered for term in ("before", "after", "within", "by "))
        )
    if expected is ExpectedAnswerType.BOOLEAN_WITH_CONDITIONS:
        return any(term in lowered for term in ("must", "required", "may", "not", "receive"))
    return True


def _relevance_terms(text: str) -> set[str]:
    return {
        match.group(0).casefold().rstrip("s")
        for match in TERM.finditer(text)
        if match.group(0).casefold() not in RELEVANCE_STOP_WORDS
    }


def _sentences(text: str) -> list[str]:
    return [item.strip() for item in re.split(r"(?<=[.!?])\s+|\n+", text) if item.strip()]


def _effective_date(text: str) -> str | None:
    match = re.search(r"\b(?:20\d{2}-\d{2}-\d{2}|20\d{2})\b", text)
    return match.group(0) if match else None


def _entities_compatible(left: str, right: str) -> bool:
    return left == "unspecified" or right == "unspecified" or left == right


def minimum_topic_alignment_default() -> float:
    return 0.35


def _conflict_terms(text: str) -> set[str]:
    return {
        value.casefold()
        for value in CONFLICT_TERM.findall(text)
        if value.casefold() not in CONFLICT_STOP_WORDS
    }


def classify_evidence(
    results: list[RetrievedChunk],
    conflicts: list[str],
    *,
    min_reranker_score: float,
    min_result_count: int,
    min_score_gap: float,
    min_relevance_score: float,
    exact_match_bonus: float = 0.0,
    direct_relevance_confirmed: bool = False,
) -> EvidenceStatus:
    if conflicts:
        return EvidenceStatus.CONFLICTING
    if len(results) < min_result_count:
        return EvidenceStatus.INSUFFICIENT
    top = results[0]
    top_score = top.reranker_score if top.reranker_score is not None else top.relevance_score
    if top_score is not None and top.exact_term_matches:
        top_score += exact_match_bonus
    if not direct_relevance_confirmed and (
        top_score is None or top_score < min(min_reranker_score, min_relevance_score)
    ):
        return EvidenceStatus.INSUFFICIENT
    if len(results) > 1:
        second = (
            results[1].reranker_score
            if results[1].reranker_score is not None
            else results[1].relevance_score
        )
        if second is not None and top_score - second < min_score_gap:
            return EvidenceStatus.WEAK
    return EvidenceStatus.SUFFICIENT
