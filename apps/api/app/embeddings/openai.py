import asyncio

import httpx

from app.core.exceptions import (
    EmbeddingProviderUnavailableError,
    EmbeddingRequestFailedError,
    InvalidEmbeddingResponseError,
)


class OpenAICompatibleEmbeddingProvider:
    def __init__(
        self,
        *,
        model_name: str,
        dimensions: int,
        batch_size: int,
        api_key: str,
        base_url: str,
        timeout: float,
        max_retries: int,
    ) -> None:
        self._model_name = model_name
        self._dimensions = dimensions
        self._batch_size = batch_size
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._max_retries = max_retries

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimensions(self) -> int:
        return self._dimensions

    @property
    def max_batch_size(self) -> int:
        return self._batch_size

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        payload = {
            "model": self._model_name,
            "input": texts,
            "dimensions": self._dimensions,
        }
        for attempt in range(self._max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self._timeout) as client:
                    response = await client.post(
                        f"{self._base_url}/embeddings",
                        headers={"Authorization": f"Bearer {self._api_key}"},
                        json=payload,
                    )
                if response.status_code in {408, 429} or response.status_code >= 500:
                    if attempt < self._max_retries:
                        await asyncio.sleep(min(2**attempt, 8))
                        continue
                    raise EmbeddingProviderUnavailableError
                if response.status_code >= 400:
                    raise EmbeddingRequestFailedError
                data = response.json().get("data")
                if not isinstance(data, list):
                    raise InvalidEmbeddingResponseError
                ordered = sorted(data, key=lambda item: item.get("index", -1))
                return [item["embedding"] for item in ordered]
            except httpx.HTTPError as exception:
                if attempt >= self._max_retries:
                    raise EmbeddingProviderUnavailableError from exception
                await asyncio.sleep(min(2**attempt, 8))
        raise EmbeddingRequestFailedError

    async def embed_query(self, text: str) -> list[float]:
        vectors = await self.embed_documents([text])
        return vectors[0]
