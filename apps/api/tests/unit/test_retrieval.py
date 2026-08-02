from uuid import uuid4

import pytest

from app.retrieval.models import RetrievedChunk
from app.retrieval.quality import possible_conflicts
from app.retrieval.scoring import distance_to_relevance


@pytest.mark.parametrize(
    ("distance", "expected"),
    [(0.0, 1.0), (1.0, 0.5), (3.0, 0.25), (-1.0, 1.0)],
)
def test_distance_to_relevance(distance: float, expected: float) -> None:
    assert distance_to_relevance(distance) == expected


def test_conflict_detection_handles_different_document_titles() -> None:
    workspace_id = uuid4()

    def candidate(title: str, text: str, rank: int) -> RetrievedChunk:
        return RetrievedChunk(
            chunk_id=uuid4(),
            document_id=uuid4(),
            workspace_id=workspace_id,
            document_title=title,
            original_filename=f"{title}.txt",
            chunk_index=0,
            text=text,
            section_title=None,
            page_start=1,
            page_end=1,
            token_count=12,
            content_hash=str(rank) * 64,
            retrieval_method="hybrid_reranked",
            initial_rank=rank,
            final_rank=rank,
        )

    first = candidate(
        "Leave Policy",
        "Full-time employees receive 20 days of annual leave per calendar year.",
        1,
    )
    second = candidate(
        "Alternate Leave Policy",
        "Full-time employees receive 18 days of annual leave per calendar year.",
        2,
    )
    assert set(possible_conflicts([first, second])) == {
        str(first.chunk_id),
        str(second.chunk_id),
    }
