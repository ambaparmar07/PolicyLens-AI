import re
from dataclasses import dataclass
from enum import StrEnum


class ExpectedAnswerType(StrEnum):
    TEXT = "text"
    NUMERIC_DURATION = "numeric_duration"
    DEADLINE = "deadline"
    IDENTIFIER = "identifier"
    BOOLEAN_WITH_CONDITIONS = "boolean_with_conditions"
    CURRENCY_LIMIT = "currency_limit"
    MULTI_PART = "multi_part"


@dataclass(frozen=True, slots=True)
class QuestionPart:
    part_id: str
    question: str
    expected_type: ExpectedAnswerType
    attributes: frozenset[str]
    entities: frozenset[str]


@dataclass(frozen=True, slots=True)
class QuestionPlan:
    original_question: str
    is_compound: bool
    parts: tuple[QuestionPart, ...]
    decomposition_method: str
    confidence: str

    @property
    def required_answer_parts(self) -> tuple[str, ...]:
        return tuple(part.part_id for part in self.parts)


ATTRIBUTE_PATTERNS: dict[str, tuple[str, ...]] = {
    "annual_leave_entitlement": (
        "annual leave",
        "annual entitlement",
        "vacation",
        "time away benefit",
    ),
    "carry_forward_limit": (
        "carry forward",
        "carried forward",
        "carry-forward",
        "keep for next year",
    ),
    "leave_request_notice": ("leave request", "request it", "advance"),
    "sick_leave_entitlement": ("sick leave",),
    "parental_leave_entitlement": ("parental leave", "caregiver"),
    "hotel_limit": ("hotel limit", "hotel rate", "per night", "lodging limit"),
    "expense_submission_deadline": (
        "expense report",
        "expense claim",
        "travel claim",
        "submit expenses",
        "expenses be submitted",
        "submission deadline",
    ),
    "receipt_requirement": ("receipt", "receipts"),
    "incident_reporting_deadline": (
        "security incident",
        "incident report",
        "reported",
        "reporting deadline",
    ),
    "incident_escalation_deadline": ("sev-1", "ciso", "escalat"),
    "log_retention": ("log retention", "logs", "retained"),
    "policy_code": ("policy code", "identifier"),
    "http_status": ("http 429", "too many requests", "retry-after"),
    "gym_membership": ("gym", "fitness membership"),
    "ceo_salary": ("ceo", "salary"),
    "free_meals": ("free meal", "meals every day"),
    "assigned_laptop": ("laptop model", "assigned laptop"),
}

ENTITY_PATTERNS: dict[str, tuple[str, ...]] = {
    "full_time_employees": ("full-time", "full time"),
    "part_time_employees": ("part-time", "part time"),
    "standard_city": ("standard-city", "standard city"),
    "high_cost_city": ("high-cost-city", "high cost city", "expensive city"),
    "sev_1": ("sev-1", "sev 1", "serious security incident"),
    "primary_caregiver": ("primary caregiver",),
    "secondary_caregiver": ("secondary caregiver",),
}


def extract_attributes(text: str) -> frozenset[str]:
    lowered = text.casefold()
    return frozenset(
        name
        for name, patterns in ATTRIBUTE_PATTERNS.items()
        if any(pattern in lowered for pattern in patterns)
    )


def extract_entities(text: str) -> frozenset[str]:
    lowered = text.casefold()
    return frozenset(
        name
        for name, patterns in ENTITY_PATTERNS.items()
        if any(pattern in lowered for pattern in patterns)
    )


def expected_answer_type(question: str) -> ExpectedAnswerType:
    lowered = question.casefold().strip()
    if (
        "policy code" in lowered
        or "what header" in lowered
        or ("what" in lowered and "model" in lowered)
        or re.search(r"\bwhat (?:is )?(?:its |the )?code\b", lowered)
    ):
        return ExpectedAnswerType.IDENTIFIER
    if "how many" in lowered or "how much" in lowered:
        if any(term in lowered for term in ("inr", "$", "hotel", "expense limit")):
            return ExpectedAnswerType.CURRENCY_LIMIT
        return ExpectedAnswerType.NUMERIC_DURATION
    # "When is a receipt required?" asks for a conditional threshold, not a
    # temporal deadline.  Attribute intent takes precedence over the leading
    # interrogative so currency/condition evidence remains compatible.
    if "receipt" in lowered and any(
        term in lowered for term in ("required", "needed", "threshold")
    ):
        return ExpectedAnswerType.BOOLEAN_WITH_CONDITIONS
    if lowered.startswith("when") or any(
        term in lowered for term in ("deadline", "how soon", "how fast", "in advance")
    ):
        return ExpectedAnswerType.DEADLINE
    if lowered.startswith(("are ", "is ", "do ", "does ", "can ")):
        return ExpectedAnswerType.BOOLEAN_WITH_CONDITIONS
    if "limit" in lowered and any(term in lowered for term in ("city", "hotel", "inr", "$")):
        return ExpectedAnswerType.CURRENCY_LIMIT
    return ExpectedAnswerType.TEXT


class DeterministicQuestionDecomposer:
    def __init__(self, *, enabled: bool = True, max_parts: int = 4) -> None:
        self._enabled = enabled
        self._max_parts = max_parts

    def decompose(self, question: str) -> QuestionPlan:
        normalized = " ".join(question.split())
        sub_questions = self._split(normalized) if self._enabled else []
        if len(sub_questions) < 2:
            sub_questions = [normalized]
        sub_questions = sub_questions[: self._max_parts]
        parts = tuple(self._part(value, index) for index, value in enumerate(sub_questions, 1))
        return QuestionPlan(
            original_question=normalized,
            is_compound=len(parts) > 1,
            parts=parts,
            decomposition_method=("deterministic_rules_v1" if len(parts) > 1 else "none"),
            confidence="high" if len(parts) > 1 else "not_applicable",
        )

    @staticmethod
    def _split(question: str) -> list[str]:
        lowered = question.casefold()
        if "standard-city" in lowered and "high-cost-city" in lowered:
            return [
                "What is the standard-city hotel limit?",
                "What is the high-cost-city hotel limit?",
            ]
        if "standard city" in lowered and (
            "high cost city" in lowered or "expensive city" in lowered
        ):
            return [
                "What is the standard city hotel limit?",
                "What is the high cost city hotel limit?",
            ]
        if "travel" in lowered and "submitted" in lowered and "receipt" in lowered:
            return [
                "When must travel expenses be submitted?",
                "When is a receipt required for travel expenses?",
            ]
        if "receipt threshold" in lowered and ("deadline" in lowered or "claim" in lowered):
            return [
                "What is the receipt threshold?",
                "What is the expense claim deadline?",
            ]
        if (
            "annual leave" in lowered
            and "carry-forward" in lowered
            and (" and " in lowered or "allowance" in lowered)
        ):
            return [
                "What is the annual leave allowance?",
                "What is the annual leave carry-forward limit?",
            ]
        if (
            "annual leave" in lowered
            and "carry forward" in lowered
            and (" and " in lowered or "allowance" in lowered)
        ):
            return [
                "What is the annual leave allowance?",
                "What is the annual leave carry forward limit?",
            ]
        if "incident" in lowered and "report" in lowered and "sev-1" in lowered:
            return [
                "When must a suspected security incident be reported?",
                "When must a SEV-1 incident be escalated to the CISO?",
            ]
        match = re.match(r"^(when .+?)\s+and\s+(when .+?)\??$", question, re.I)
        if match:
            return [f"{match.group(1)}?", f"{match.group(2)}?"]
        return []

    @staticmethod
    def _part(question: str, index: int) -> QuestionPart:
        attributes = set(extract_attributes(question))
        if "policy_code" in attributes:
            attributes = {"policy_code"}
        elif "http_status" in attributes and "header" in question.casefold():
            attributes = {"http_status"}
        for specific, broader in (
            ("carry_forward_limit", "annual_leave_entitlement"),
            ("receipt_requirement", "expense_submission_deadline"),
            ("incident_escalation_deadline", "incident_reporting_deadline"),
        ):
            if specific in attributes:
                attributes.discard(broader)
        frozen_attributes = frozenset(attributes)
        entities = extract_entities(question)
        attribute_label = next(iter(sorted(frozen_attributes)), f"part_{index}")
        entity_label = next(iter(sorted(entities)), "")
        label = f"{attribute_label}:{entity_label}" if entity_label else attribute_label
        return QuestionPart(
            part_id=label,
            question=question,
            expected_type=expected_answer_type(question),
            attributes=frozen_attributes,
            entities=entities,
        )
