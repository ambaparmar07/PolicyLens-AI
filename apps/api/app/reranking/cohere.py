import asyncio

import httpx

from app.retrieval.models import RetrievedChunk


class CohereCompatibleReranker:
    def __init__(
        self,
        *,
        model_name: str,
        api_key: str,
        base_url: str,
        timeout: float,
        max_retries: int,
    ) -> None:
        self._model_name = model_name
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._max_retries = max_retries

    @property
    def model_name(self) -> str:
        return self._model_name

    async def rerank(
        self,
        query: str,
        candidates: list[RetrievedChunk],
        top_n: int,
    ) -> list[RetrievedChunk]:
        documents = [
            f"Document: {item.document_title}\nSection: {item.section_title or ''}\n\n{item.text}"
            for item in candidates
        ]
        for attempt in range(self._max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.post(
                        f"{self._base_url}/rerank",
                        headers={"Authorization": f"Bearer {self._api_key}"},
                        json={
                            "model": self._model_name,
                            "query": query,
                            "documents": documents,
                            "top_n": top_n,
                        },
                    )
                response.raise_for_status()
                rows = response.json()["results"]
                return [
                    candidates[row["index"]].copy(
                        final_rank=rank,
                        reranker_score=float(row["relevance_score"]),
                    )
                    for rank, row in enumerate(rows, start=1)
                ]
            except (httpx.HTTPError, KeyError, TypeError, ValueError):
                if attempt == self._max_retries:
                    raise
                await asyncio.sleep(min(2**attempt, 8))
        return candidates[:top_n]
