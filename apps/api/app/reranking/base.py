from typing import Protocol

from app.retrieval.models import RetrievedChunk


class Reranker(Protocol):
    @property
    def model_name(self) -> str: ...

    async def rerank(
        self,
        query: str,
        candidates: list[RetrievedChunk],
        top_n: int,
    ) -> list[RetrievedChunk]: ...
