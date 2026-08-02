from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.models.document_version import DocumentVersion
from app.models.retrieval_analytics import AnswerFeedbackLog, SearchQueryLog


@pytest.mark.asyncio
async def test_document_version_model_instantiation() -> None:
    workspace_id = uuid4()
    document_id = uuid4()
    version = DocumentVersion(
        workspace_id=workspace_id,
        document_id=document_id,
        version_number=1,
        title="Policy Document v1",
        checksum="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        storage_path="/storage/docs/v1.pdf",
        file_size_bytes=1024,
    )
    assert version.version_number == 1
    assert version.title == "Policy Document v1"


@pytest.mark.asyncio
async def test_retrieval_analytics_models() -> None:
    workspace_id = uuid4()
    query_log = SearchQueryLog(
        workspace_id=workspace_id,
        query_text="Security policy details",
        latency_ms=125.5,
        retrieved_chunks_count=4,
        prompt_version="v1",
        embedding_model="text-embedding-3-small",
        llm_model="gpt-4o",
        answer_generated=True,
    )
    assert query_log.query_text == "Security policy details"
    assert query_log.answer_generated is True

    feedback = AnswerFeedbackLog(
        workspace_id=workspace_id,
        search_query_log_id=query_log.id,
        thumbs_up=True,
        feedback_text="Very helpful answer!",
        is_hallucination=False,
    )
    assert feedback.thumbs_up is True
    assert feedback.is_hallucination is False
