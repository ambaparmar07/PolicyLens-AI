import hashlib
import math
import re


class DeterministicEmbeddingProvider:
    def __init__(
        self,
        *,
        dimensions: int = 256,
        model_name: str = "policylens-deterministic-v1",
        batch_size: int = 128,
    ) -> None:
        self._dimensions = dimensions
        self._model_name = model_name
        self._batch_size = batch_size

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimensions(self) -> int:
        return self._dimensions

    @property
    def max_batch_size(self) -> int:
        return self._batch_size

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self._dimensions
        terms = re.findall(r"[a-z0-9]+", text.lower())
        for term in terms:
            digest = hashlib.sha256(term.encode()).digest()
            index = int.from_bytes(digest[:4], "big") % self._dimensions
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        return [value / norm for value in vector] if norm else vector

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(text) for text in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._embed(text)
