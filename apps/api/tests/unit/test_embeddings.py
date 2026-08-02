from uuid import uuid4

import pytest

from app.embeddings.batching import embed_in_batches, split_batches
from app.embeddings.deterministic import DeterministicEmbeddingProvider
from app.embeddings.input import embedding_input_hash, needs_embedding
from app.models.document_chunk import ChunkIndexStatus, DocumentChunk


def test_split_batches_preserves_order() -> None:
    assert split_batches([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]


@pytest.mark.asyncio
async def test_deterministic_embeddings_are_stable_and_well_formed() -> None:
    provider = DeterministicEmbeddingProvider(dimensions=16, batch_size=2)
    first = await embed_in_batches(provider, ["annual leave", "security incident"])
    second = await embed_in_batches(provider, ["annual leave", "security incident"])
    assert first == second
    assert len(first) == 2
    assert all(len(vector) == 16 for vector in first)
    assert first[0] != first[1]


def test_embedding_hash_and_stale_decision() -> None:
    chunk = DocumentChunk(
        id=uuid4(),
        document_id=uuid4(),
        workspace_id=uuid4(),
        chunk_index=0,
        text="Employees receive 20 paid leave days.",
        token_count=6,
        character_count=38,
        source_type="text",
        content_hash="a" * 64,
        metadata_json={},
    )
    expected = embedding_input_hash(
        chunk,
        model_name="test",
        dimensions=16,
        template_version="v1",
    )
    assert needs_embedding(chunk, expected, force=False)
    chunk.embedding_input_hash = expected
    chunk.index_status = ChunkIndexStatus.INDEXED
    assert not needs_embedding(chunk, expected, force=False)
    assert needs_embedding(chunk, expected, force=True)
