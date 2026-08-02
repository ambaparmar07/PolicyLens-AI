import asyncio
import re
from typing import Any

from app.answers.question_analysis import (
    DeterministicQuestionDecomposer,
    ExpectedAnswerType,
    QuestionPart,
    extract_attributes,
    extract_entities,
)
from app.core.exceptions import LLMProviderUnavailableError, LLMRequestTimeoutError

SOURCE_PATTERN = re.compile(
    r"\[SOURCE (C\d+)\]\n(?P<header>.*?)\nText:\n(?P<text>.*?)\n\[END SOURCE \1\]",
    re.DOTALL,
)
WORD_PATTERN = re.compile(r"[A-Za-z0-9$-]+")
STOP_WORDS = {
    "a",
    "an",
    "are",
    "do",
    "does",
    "how",
    "is",
    "of",
    "the",
    "to",
    "what",
    "when",
    "with",
    "company",
    "employees",
    "provided",
}


def _terms(value: str) -> set[str]:
    terms: set[str] = set()
    for token in WORD_PATTERN.findall(value):
        normalized = token.casefold()
        terms.add(normalized)
        terms.update(part for part in normalized.split("-") if part)
        if normalized.endswith("s") and len(normalized) > 4:
            terms.add(normalized[:-1])
    return terms


class DeterministicLLMProvider:
    def __init__(
        self,
        *,
        model_name: str,
        maximum_context_tokens: int,
        simulation: str = "success",
    ) -> None:
        self._model_name = model_name
        self._maximum_context_tokens = maximum_context_tokens
        self._simulation = simulation

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def provider_name(self) -> str:
        return "deterministic"

    @property
    def supports_json_schema(self) -> bool:
        return True

    @property
    def maximum_context_tokens(self) -> int:
        return self._maximum_context_tokens

    async def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema_name: str,
        json_schema: dict[str, Any],
    ) -> dict[str, Any]:
        del system_prompt, schema_name, json_schema
        if self._simulation == "failure":
            raise LLMProviderUnavailableError
        if self._simulation == "timeout":
            await asyncio.sleep(0)
            raise LLMRequestTimeoutError
        if self._simulation == "invalid_json":
            return {"invalid": object()}
        sources = [
            (match.group(1), match.group("header").strip(), match.group("text").strip())
            for match in SOURCE_PATTERN.finditer(user_prompt)
        ]
        if not sources:
            return self._insufficient()
        question = user_prompt.rsplit("User question:", 1)[-1].split("\n", 1)[0].strip()
        plan = DeterministicQuestionDecomposer().decompose(question)
        selected: list[tuple[QuestionPart, str, str]] = []
        for part in plan.parts:
            candidates: list[tuple[float, str, str]] = []
            for citation_id, header, text in sources:
                for sentence in _sentences(text):
                    score = _sentence_score(part, sentence, context=f"{header} {text}")
                    if score > 0:
                        candidates.append((score, citation_id, sentence))
            if not candidates:
                return self._insufficient()
            _, citation_id, sentence = max(candidates, key=lambda item: (item[0], len(item[2])))
            selected.append((part, citation_id, sentence))
            if "receipt_requirement" in part.attributes:
                complementary = next(
                    (
                        (part, source_id, value)
                        for _, source_id, value in sorted(candidates, reverse=True)
                        if value != sentence
                        and any(
                            term in value.casefold()
                            for term in ("without a receipt", "or less", "not required")
                        )
                    ),
                    None,
                )
                if complementary is not None:
                    selected.append(complementary)
        unique: list[tuple[QuestionPart, str, str]] = []
        seen: set[tuple[str, str]] = set()
        for item in selected:
            key = (item[1], item[2])
            if key not in seen or plan.is_compound:
                unique.append(item)
                seen.add(key)
        claims = [
            {
                "claim_id": f"CL{index}",
                "text": sentence,
                "citation_ids": [citation_id],
                "answer_part_id": part.part_id,
            }
            for index, (part, citation_id, sentence) in enumerate(unique, 1)
        ]
        # Keep one claim per required answer part for completeness validation,
        # but render a shared evidence sentence only once for the user.  The
        # citation IDs are part of the key so identical prose from different
        # sources (or with different support) is never merged.
        rendered: list[str] = []
        rendered_keys: set[tuple[str, tuple[str, ...]]] = set()
        for _, citation_id, sentence in unique:
            key = _claim_render_key(sentence, (citation_id,))
            if key in rendered_keys:
                continue
            rendered_keys.add(key)
            rendered.append(f"{sentence} [{citation_id}]")
        answer = " ".join(rendered)
        used_ids = list(dict.fromkeys(citation_id for _, citation_id, _ in unique))
        output: dict[str, Any] = {
            "status": "answered",
            "answer": answer,
            "claims": claims,
            "used_citation_ids": used_ids,
            "confidence_label": "high",
            "conflict_summary": None,
        }
        if self._simulation == "malformed_citations":
            output["claims"][0]["citation_ids"] = ["C999"]
            output["used_citation_ids"] = ["C999"]
            output["answer"] = re.sub(r"\[C\d+\]", "[C999]", answer)
        elif self._simulation == "missing_inline":
            output["answer"] = " ".join(sentence for _, _, sentence in unique)
        elif self._simulation == "unsupported_claim":
            output["claims"][0]["text"] = "Employees receive 999 days of annual leave."
            output["answer"] = "Employees receive 999 days of annual leave. [C1]"
        return output

    @staticmethod
    def _insufficient() -> dict[str, Any]:
        return {
            "status": "insufficient_evidence",
            "answer": (
                "I could not find enough evidence in the provided documents "
                "to answer this question."
            ),
            "claims": [],
            "used_citation_ids": [],
            "confidence_label": "low",
            "conflict_summary": None,
        }


def _sentences(text: str) -> list[str]:
    return [item.strip() for item in re.split(r"(?<=[.!?])\s+|\n+", text) if item.strip()]


def _claim_render_key(text: str, citation_ids: tuple[str, ...]) -> tuple[str, tuple[str, ...]]:
    normalized_text = " ".join(text.split()).casefold()
    return normalized_text, tuple(sorted(citation_ids))


def _sentence_score(part: QuestionPart, sentence: str, *, context: str = "") -> float:
    question_terms = {
        token for token in _terms(part.question) if token not in STOP_WORDS and len(token) > 2
    }
    sentence_terms = _terms(sentence)
    # Score the claim sentence itself first.  A chunk can contain several policy
    # fields, so inheriting every attribute from the surrounding chunk makes an
    # entitlement sentence look like a carry-forward sentence (and vice versa).
    # Context is only a fallback for terse sentences whose heading carries the
    # otherwise missing subject.
    attributes = extract_attributes(sentence)
    if not attributes:
        attributes = extract_attributes(context)
    entities = extract_entities(sentence)
    if not entities:
        entities = extract_entities(context)
    if not _sentence_answer_compatible(part.expected_type, sentence):
        return 0.0
    if part.attributes and not part.attributes & attributes:
        return 0.0
    if part.entities and entities and not part.entities & entities:
        return 0.0
    overlap = len(question_terms & sentence_terms) / max(len(question_terms), 1)
    attribute_bonus = 2.0 if part.attributes & attributes else 0.0
    entity_bonus = 1.0 if part.entities & entities else 0.0
    requirement_bonus = (
        1.5
        if "receipt_requirement" in part.attributes
        and any(term in sentence.casefold() for term in ("required", "must"))
        else 0.0
    )
    intent_bonus = (
        2.0
        if "http_status" in part.attributes
        and any(term in part.question.casefold() for term in ("header", "happens after"))
        and any(term in sentence.casefold() for term in ("retry-after", "wait before retry"))
        else 0.0
    )
    header_bonus = (
        1.0
        if "http_status" in part.attributes
        and "happens after" in part.question.casefold()
        and "retry-after" in sentence.casefold()
        else 0.0
    )
    return (
        overlap
        + attribute_bonus
        + entity_bonus
        + requirement_bonus
        + intent_bonus
        + header_bonus
    )


def _sentence_answer_compatible(expected: ExpectedAnswerType, sentence: str) -> bool:
    if expected is ExpectedAnswerType.IDENTIFIER:
        return bool(
            re.search(r"\b[A-Z]{2,}(?:-[A-Z0-9]+)+\b", sentence)
            or re.search(r"\bRetry-After\b", sentence, re.I)
        )
    if expected is ExpectedAnswerType.CURRENCY_LIMIT:
        return bool(re.search(r"(?:INR|USD|\$)\s*\d", sentence, re.I))
    if expected in {ExpectedAnswerType.NUMERIC_DURATION, ExpectedAnswerType.DEADLINE}:
        duration = bool(
            re.search(
                r"\b\d+(?:[,.]\d+)?(?:\s+[A-Za-z-]+){0,4}\s+"
                r"(?:minutes?|hours?|days?|weeks?|months?|years?)\b",
                sentence,
                re.I,
            )
        )
        calendar_date = bool(
            re.search(
                r"\b(?:January|February|March|April|May|June|July|August|"
                r"September|October|November|December)\s+\d{1,2}\b",
                sentence,
                re.I,
            )
        )
        return duration or (expected is ExpectedAnswerType.DEADLINE and calendar_date)
    return True
