import asyncio
from functools import lru_cache

from app.retrieval.models import RetrievedChunk


@lru_cache(maxsize=2)
def _load_model(model_name: str) -> object:
    from sentence_transformers import CrossEncoder

    return CrossEncoder(model_name, device="cpu")


class LocalCrossEncoderReranker:
    def __init__(self, model_name: str) -> None:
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
        model = await asyncio.to_thread(_load_model, self._model_name)
        pairs = [
            (
                query,
                f"{item.document_title}\n{item.section_title or ''}\n{item.text}",
            )
            for item in candidates
        ]
        scores = await asyncio.to_thread(model.predict, pairs)
        scored = [
            item.copy(reranker_score=float(score))
            for item, score in zip(candidates, scores, strict=True)
        ]
        ordered = sorted(
            scored,
            key=lambda item: item.reranker_score or float("-inf"),
            reverse=True,
        )
        return [item.copy(final_rank=rank) for rank, item in enumerate(ordered[:top_n], start=1)]
