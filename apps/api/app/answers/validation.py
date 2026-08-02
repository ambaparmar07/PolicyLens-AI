import re

from app.answers.models import (
    EvidenceContext,
    GroundedAnswerOutput,
    GroundedAnswerStatus,
    ValidationResult,
)
from app.core.config import Settings

CITATION_MARKER = re.compile(r"\[(C[1-9]\d*)\]")
VALUE_PATTERN = re.compile(
    r"(?:\$\s*)?\b\d+(?:[.,]\d+)?(?:\s*%|\s+(?:days?|hours?|years?|months?))?",
    re.IGNORECASE,
)
IDENTIFIER_PATTERN = re.compile(r"\b[A-Z]{2,}(?:-[A-Z0-9]+)+\b")
TERM_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9'-]{2,}")
STOP_WORDS = {
    "and",
    "are",
    "for",
    "from",
    "have",
    "into",
    "must",
    "not",
    "per",
    "the",
    "this",
    "through",
    "with",
}


class CitationValidator:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def validate(
        self,
        output: GroundedAnswerOutput,
        context: EvidenceContext,
    ) -> ValidationResult:
        errors: list[str] = []
        allowed = set(context.citation_map)
        claim_ids: list[str] = []
        for claim in output.claims:
            if self._settings.citation_require_every_claim and not claim.citation_ids:
                errors.append(f"{claim.claim_id}:missing_citations")
            if len(claim.citation_ids) > self._settings.citation_max_citations_per_claim:
                errors.append(f"{claim.claim_id}:too_many_citations")
            unknown = set(claim.citation_ids) - allowed
            if unknown and self._settings.citation_reject_unknown_ids:
                errors.append(f"{claim.claim_id}:unknown_citations")
            if claim.text.casefold() not in output.answer.casefold():
                errors.append(f"{claim.claim_id}:claim_not_in_answer")
            claim_ids.extend(claim.citation_ids)
        used = set(claim_ids)
        if used != set(output.used_citation_ids):
            errors.append("used_citation_ids_mismatch")
        markers = set(CITATION_MARKER.findall(output.answer))
        if self._settings.citation_require_inline_markers and markers != used:
            errors.append("inline_citation_markers_mismatch")
        if output.status is GroundedAnswerStatus.INSUFFICIENT_EVIDENCE and (
            output.claims or output.used_citation_ids or markers
        ):
            errors.append("insufficient_evidence_contains_claims")
        return ValidationResult(not errors, errors, {"allowed_ids": sorted(allowed)})


class DeterministicGroundednessValidator:
    def validate(
        self,
        output: GroundedAnswerOutput,
        context: EvidenceContext,
    ) -> ValidationResult:
        errors: list[str] = []
        support: dict[str, str] = {}
        for claim in output.claims:
            evidence = " ".join(
                context.citation_map[citation].chunk.text
                for citation in claim.citation_ids
                if citation in context.citation_map
            )
            if not evidence.strip():
                errors.append(f"{claim.claim_id}:empty_evidence")
                support[claim.claim_id] = "unsupported"
                continue
            claim_values = {value.casefold() for value in VALUE_PATTERN.findall(claim.text)}
            evidence_values = {value.casefold() for value in VALUE_PATTERN.findall(evidence)}
            claim_ids = set(IDENTIFIER_PATTERN.findall(claim.text))
            evidence_ids = set(IDENTIFIER_PATTERN.findall(evidence))
            if not claim_values.issubset(evidence_values) or not claim_ids.issubset(evidence_ids):
                errors.append(f"{claim.claim_id}:unsupported_value_or_identifier")
                support[claim.claim_id] = "unsupported"
                continue
            claim_terms = {
                item.casefold()
                for item in TERM_PATTERN.findall(claim.text)
                if item.casefold() not in STOP_WORDS
            }
            evidence_terms = {item.casefold() for item in TERM_PATTERN.findall(evidence)}
            overlap = len(claim_terms & evidence_terms) / max(len(claim_terms), 1)
            if overlap < 0.45:
                errors.append(f"{claim.claim_id}:insufficient_term_overlap")
                support[claim.claim_id] = "partially_supported"
            else:
                support[claim.claim_id] = "supported"
        return ValidationResult(not errors, errors, {"claims": support})
