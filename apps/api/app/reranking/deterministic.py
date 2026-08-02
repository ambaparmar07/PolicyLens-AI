import re

from app.retrieval.models import RetrievedChunk

TOKEN = re.compile(r"[A-Za-z0-9]+(?:[-.][A-Za-z0-9]+)*")
STOP_WORDS = {
    "a",
    "an",
    "are",
    "company",
    "do",
    "does",
    "employees",
    "for",
    "how",
    "is",
    "of",
    "provide",
    "provided",
    "the",
    "to",
    "what",
    "when",
    "with",
}


def _terms(value: str) -> set[str]:
    return {
        match.group(0).casefold()
        for match in TOKEN.finditer(value)
        if match.group(0).casefold() not in STOP_WORDS
    }


class DeterministicReranker:
    def __init__(self, model_name: str = "policylens-lexical-v1") -> None:
        self._model_name = model_name

    @property
    def model_name(self) -> str:
        return self._model_name

    async def rerank(
        self,
        query: str,
        candidates: list[RetrievedChunk],
        top_n: int,
    ) -> list[RetrievedChunk]:
        query_terms = _terms(query)
        scored: list[RetrievedChunk] = []
        for candidate in candidates:
            passage = f"{candidate.document_title} {candidate.section_title or ''} {candidate.text}"
            passage_terms = _terms(passage)
            overlap = len(query_terms & passage_terms) / max(len(query_terms), 1)
            exact_bonus = 0.15 if candidate.exact_term_matches else 0.0
            initial = candidate.relevance_score or 0.0
            score = (
                min(1.0, 0.65 * overlap + 0.25 * initial + exact_bonus)
                if overlap or exact_bonus
                else 0.0
            )
            scored.append(candidate.copy(reranker_score=score))
        ordered = sorted(
            scored,
            key=lambda item: (item.reranker_score or 0.0, -item.initial_rank),
            reverse=True,
        )
        return [
            candidate.copy(final_rank=rank)
            for rank, candidate in enumerate(ordered[:top_n], start=1)
        ]
