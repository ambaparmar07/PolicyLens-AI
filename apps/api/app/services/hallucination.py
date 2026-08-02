from dataclasses import dataclass
from typing import Any

import structlog

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class HallucinationReport:
    is_hallucination: bool
    severity: str  # "none", "low", "medium", "high"
    reason: str
    confidence_score: float


class HallucinationDetector:
    def check_answer(
        self,
        query: str,
        answer: str,
        retrieved_chunks: list[dict[str, Any]],
        citations: list[dict[str, Any]] | None = None,
    ) -> HallucinationReport:
        if not answer or not retrieved_chunks:
            return HallucinationReport(
                is_hallucination=True,
                severity="high",
                reason="Answer generated with zero retrieved context chunks.",
                confidence_score=0.0,
            )

        # Check for citation coverage
        if not citations and len(answer) > 100:
            return HallucinationReport(
                is_hallucination=True,
                severity="medium",
                reason="Long answer generated without specific claim citations.",
                confidence_score=0.4,
            )

        # Compute simple context overlap ratio
        chunk_text = " ".join([str(c.get("content", "")) for c in retrieved_chunks]).lower()
        answer_words = [w.lower() for w in answer.split() if len(w) > 4]
        if not answer_words:
            return HallucinationReport(
                is_hallucination=False,
                severity="none",
                reason="Answer verified.",
                confidence_score=0.9,
            )

        matches = sum(1 for w in answer_words if w in chunk_text)
        overlap_ratio = matches / len(answer_words)

        if overlap_ratio < 0.2:
            return HallucinationReport(
                is_hallucination=True,
                severity="high",
                reason=f"Low content overlap ({round(overlap_ratio, 2)}) with retrieved documents.",
                confidence_score=0.2,
            )

        return HallucinationReport(
            is_hallucination=False,
            severity="none",
            reason="Answer grounded in retrieved context.",
            confidence_score=round(min(0.95, overlap_ratio + 0.3), 2),
        )
