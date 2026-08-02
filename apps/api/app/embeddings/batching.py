import time
from collections.abc import Sequence

import structlog

from app.core.exceptions import (
    EmbeddingDimensionMismatchError,
    InvalidEmbeddingResponseError,
)
from app.embeddings.base import EmbeddingProvider

logger = structlog.get_logger(__name__)


def split_batches[T](items: Sequence[T], size: int) -> list[list[T]]:
    return [list(items[start : start + size]) for start in range(0, len(items), size)]


async def embed_in_batches(
    provider: EmbeddingProvider,
    texts: list[str],
) -> list[list[float]]:
    output: list[list[float]] = []
    batches = split_batches(texts, provider.max_batch_size)
    for number, batch in enumerate(batches, start=1):
        started = time.perf_counter()
        vectors = await provider.embed_documents(batch)
        if len(vectors) != len(batch):
            raise InvalidEmbeddingResponseError
        if any(len(vector) != provider.dimensions for vector in vectors):
            raise EmbeddingDimensionMismatchError(provider.dimensions)
        output.extend(vectors)
        logger.info(
            "embedding_batch_completed",
            batch_number=number,
            batch_count=len(batches),
            item_count=len(batch),
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
            model=provider.model_name,
        )
    return output
