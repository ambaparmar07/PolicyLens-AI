import re
from dataclasses import dataclass

from app.retrieval.models import QueryClassification

QUOTED_PHRASE = re.compile(r'"([^"\n]{2,100})"')
POLICY_CODE = re.compile(r"\b[A-Z]{2,10}(?:-[A-Z0-9]{2,12}){1,4}\b")
SECTION_NUMBER = re.compile(r"\b(?:section\s+)?\d{1,3}(?:\.\d{1,3})+\b", re.IGNORECASE)
ERROR_CODE = re.compile(r"\b(?:HTTP\s*)?[1-5]\d{2}\b", re.IGNORECASE)
MODEL_NUMBER = re.compile(r"\b[A-Z][A-Za-z0-9]+-[A-Z0-9]{2,}\b")
ACRONYM = re.compile(r"\b[A-Z]{2,8}\b")


@dataclass(frozen=True, slots=True)
class QueryAnalysis:
    classification: QueryClassification
    quoted_phrases: tuple[str, ...]
    policy_codes: tuple[str, ...]
    section_numbers: tuple[str, ...]
    error_codes: tuple[str, ...]
    model_numbers: tuple[str, ...]
    acronyms: tuple[str, ...]

    @property
    def exact_identifiers(self) -> tuple[str, ...]:
        return tuple(
            dict.fromkeys(
                (
                    *self.quoted_phrases,
                    *self.policy_codes,
                    *self.section_numbers,
                    *self.error_codes,
                    *self.model_numbers,
                    *self.acronyms,
                )
            )
        )


def analyze_query(query: str) -> QueryAnalysis:
    quoted = tuple(match.group(1) for match in QUOTED_PHRASE.finditer(query))
    policies = tuple(match.group(0) for match in POLICY_CODE.finditer(query))
    sections = tuple(match.group(0) for match in SECTION_NUMBER.finditer(query))
    errors = tuple(match.group(0) for match in ERROR_CODE.finditer(query))
    models = tuple(match.group(0) for match in MODEL_NUMBER.finditer(query))
    acronyms = tuple(
        value
        for value in (match.group(0) for match in ACRONYM.finditer(query))
        if value not in {"HTTP"} and value not in policies
    )
    exact_count = sum(map(len, (quoted, policies, sections, errors, models, acronyms)))
    word_count = len(query.split())
    if policies:
        classification = QueryClassification.POLICY_CODE
    elif errors:
        classification = QueryClassification.ERROR_CODE
    elif exact_count and word_count <= 5:
        classification = QueryClassification.EXACT_IDENTIFIER
    elif exact_count:
        classification = QueryClassification.MIXED
    else:
        classification = QueryClassification.CONCEPTUAL
    return QueryAnalysis(
        classification=classification,
        quoted_phrases=quoted,
        policy_codes=policies,
        section_numbers=sections,
        error_codes=errors,
        model_numbers=models,
        acronyms=acronyms,
    )


def choose_alpha(analysis: QueryAnalysis, configured_alpha: float) -> float:
    if analysis.classification is QueryClassification.CONCEPTUAL:
        return 0.7
    if analysis.classification in {
        QueryClassification.EXACT_IDENTIFIER,
        QueryClassification.ERROR_CODE,
        QueryClassification.POLICY_CODE,
    }:
        return 0.2
    return configured_alpha
