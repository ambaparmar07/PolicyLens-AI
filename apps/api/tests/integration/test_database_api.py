import os
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import UUID

import fitz
import httpx
import pytest
import pytest_asyncio
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from alembic import command
from alembic.config import Config
from app.core.config import get_settings
from app.db.session import get_db_session
from app.main import app
from app.models.answer import AnswerRequest
from app.models.document import Document, DocumentStatus
from app.models.workspace import Workspace
from app.repositories.workspace import WorkspaceRepository
from app.services.document import DocumentService

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="TEST_DATABASE_URL is required for PostgreSQL integration tests",
)


@pytest.fixture(scope="module", autouse=True)
def migrated_database() -> None:
    if not TEST_DATABASE_URL:
        return
    config = Config(str(Path(__file__).parents[2] / "alembic.ini"))
    command.upgrade(config, "head")


@pytest_asyncio.fixture
async def session() -> AsyncIterator[AsyncSession]:
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is required")
    url = TEST_DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://", 1)
    test_engine = create_async_engine(url, pool_pre_ping=True)
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with session_factory() as database_session:
        await database_session.execute(delete(AnswerRequest))
        await database_session.execute(delete(Document))
        await database_session.execute(delete(Workspace))
        await database_session.commit()
        yield database_session
        await database_session.rollback()
    await test_engine.dispose()


@pytest_asyncio.fixture
async def client(session: AsyncSession) -> AsyncIterator[httpx.AsyncClient]:
    async def override_session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_db_session] = override_session
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as api_client:
        yield api_client
    app.dependency_overrides.clear()


async def create_workspace(
    client: httpx.AsyncClient,
    *,
    name: str = "Human Resources",
    slug: str = "human-resources",
) -> dict[str, object]:
    response = await client.post(
        "/api/v1/workspaces",
        json={"name": name, "slug": slug, "description": "HR policies"},
    )
    assert response.status_code == 201
    return response.json()


@pytest.mark.asyncio
async def test_conversation_crud_filters_status_and_workspace_isolation(
    client: httpx.AsyncClient,
) -> None:
    workspace = await create_workspace(
        client, name="Conversation workspace", slug="conversation-workspace"
    )
    other = await create_workspace(
        client, name="Other conversation workspace", slug="other-conversation-workspace"
    )
    document = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        json={"original_filename": "leave.txt", "title": "Leave Policy"},
    )
    assert document.status_code == 201
    document_id = document.json()["id"]

    created = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/conversations",
        json={
            "document_ids": [document_id],
            "default_retrieval_strategy": "hybrid",
            "query_rewrite_enabled": True,
        },
    )
    assert created.status_code == 201, created.text
    conversation = created.json()
    assert conversation["title"] == "New conversation"
    assert conversation["document_ids"] == [document_id]

    listed = await client.get(f"/api/v1/workspaces/{workspace['id']}/conversations")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    loaded = await client.get(
        f"/api/v1/workspaces/{workspace['id']}/conversations/{conversation['id']}"
    )
    assert loaded.status_code == 200
    assert loaded.json()["messages"] == []

    isolated = await client.get(
        f"/api/v1/workspaces/{other['id']}/conversations/{conversation['id']}"
    )
    assert isolated.status_code == 404

    updated = await client.patch(
        f"/api/v1/workspaces/{workspace['id']}/conversations/{conversation['id']}",
        json={"title": "<b>Annual Leave</b> [C1]", "status": "archived"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["title"] == "Annual Leave"
    assert updated.json()["status"] == "archived"

    reopened = await client.patch(
        f"/api/v1/workspaces/{workspace['id']}/conversations/{conversation['id']}",
        json={"status": "active"},
    )
    assert reopened.status_code == 200

    invalid_filter = await client.patch(
        f"/api/v1/workspaces/{workspace['id']}/conversations/{conversation['id']}",
        json={"document_ids": [str(other["id"])]},
    )
    assert invalid_filter.status_code == 422
    assert invalid_filter.json()["error"]["code"] == "invalid_conversation_document_filter"

    deleted = await client.delete(
        f"/api/v1/workspaces/{workspace['id']}/conversations/{conversation['id']}"
    )
    assert deleted.status_code == 204
    after_delete = await client.get(f"/api/v1/workspaces/{workspace['id']}/conversations")
    assert after_delete.json()["total"] == 0


@pytest.mark.asyncio
async def test_conversation_message_order_answer_link_and_duplicate_guards(
    session: AsyncSession,
) -> None:
    from sqlalchemy.exc import IntegrityError

    from app.models.answer import AnswerRequest, AnswerStatus
    from app.models.conversation import Conversation, ConversationMessage
    from app.repositories.conversation_message import ConversationMessageRepository

    workspace = Workspace(name="Message workspace", slug="message-workspace")
    session.add(workspace)
    await session.flush()
    conversation = Conversation(
        workspace_id=workspace.id,
        title="Messages",
        default_retrieval_strategy="hybrid_reranked",
    )
    session.add(conversation)
    await session.flush()
    messages = ConversationMessageRepository(session)
    user = await messages.create_user_message(
        conversation_id=conversation.id,
        workspace_id=workspace.id,
        content="How much annual leave is provided?",
        sequence_number=0,
        token_count=7,
        idempotency_key="turn-message-0001",
    )
    assistant = await messages.create_processing_assistant_message(
        conversation_id=conversation.id,
        workspace_id=workspace.id,
        reply_to_message_id=user.id,
        sequence_number=1,
    )
    answer = AnswerRequest(
        workspace_id=workspace.id,
        question=user.content,
        original_query=user.content,
        retrieval_strategy="hybrid_reranked",
        answer_status=AnswerStatus.ANSWERED,
        answer_text="Employees receive 20 days. [C1]",
    )
    session.add(answer)
    await session.flush()
    await messages.complete_assistant_message(
        assistant,
        content=answer.answer_text or "",
        standalone_query=user.content,
        answer_request_id=answer.id,
        model_name="deterministic-answer-v1",
        prompt_version="v1",
        token_count=6,
        history_message_ids=[],
        document_ids=[],
        context_classification="standalone",
        resolution_method="deterministic_rule_based",
        resolution_confidence="high",
        resolution_metadata={"latest_sequence_number": 1},
    )
    await session.commit()

    ordered, total = await messages.list_by_conversation(conversation.id, limit=10, offset=0)
    assert total == 2
    assert [item.sequence_number for item in ordered] == [0, 1]
    assert ordered[1].answer_request_id == answer.id

    duplicate = ConversationMessage(
        conversation_id=conversation.id,
        workspace_id=workspace.id,
        role="user",
        status="completed",
        content=user.content,
        sequence_number=2,
        idempotency_key="turn-message-0001",
    )
    session.add(duplicate)
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()


@pytest.mark.asyncio
async def test_grounded_answer_persistence_history_and_workspace_isolation(
    session: AsyncSession,
) -> None:
    from app.core.config import get_settings
    from app.llm.deterministic import DeterministicLLMProvider
    from app.models.document_chunk import DocumentChunk
    from app.retrieval.models import RetrievalStrategy, RetrievedChunk
    from app.services.grounded_answer import GroundedAnswerService
    from app.services.retrieval import RetrievalResponse

    workspace = Workspace(name="Answers", slug="answers")
    other = Workspace(name="Other answers", slug="other-answers")
    session.add_all([workspace, other])
    await session.flush()
    document = Document(
        workspace_id=workspace.id,
        original_filename="leave.txt",
        title="Leave Policy",
        status=DocumentStatus.READY,
        chunk_count=1,
    )
    session.add(document)
    await session.flush()
    stored_chunk = DocumentChunk(
        document_id=document.id,
        workspace_id=workspace.id,
        chunk_index=0,
        text="Full-time employees receive 20 days of annual leave.",
        token_count=9,
        character_count=53,
        section_title="Entitlement",
        source_type="text",
        content_hash="f" * 64,
    )
    session.add(stored_chunk)
    await session.commit()

    class FakeRetrieval:
        async def search(self, *_args: object, **_kwargs: object) -> RetrievalResponse:
            result = RetrievedChunk(
                chunk_id=stored_chunk.id,
                document_id=document.id,
                workspace_id=workspace.id,
                document_title=document.title,
                original_filename=document.original_filename,
                chunk_index=0,
                text=stored_chunk.text,
                section_title=stored_chunk.section_title,
                page_start=None,
                page_end=None,
                token_count=stored_chunk.token_count,
                content_hash=stored_chunk.content_hash,
                retrieval_method="hybrid_reranked",
                initial_rank=1,
                final_rank=1,
                relevance_score=0.95,
                reranker_score=0.98,
            )
            return RetrievalResponse(
                original_query="How many annual leave days are provided?",
                search_query="How many annual leave days are provided?",
                query_rewritten=False,
                query_classification="conceptual",
                strategy="hybrid_reranked",
                evidence_status="sufficient",
                conflicting_chunk_ids=[],
                candidate_count=1,
                result_count=1,
                duration_ms=1,
                results=[result],
                supporting_results=[result],
                debug={},
            )

        async def close(self) -> None:
            return None

    current_settings = get_settings()
    service = GroundedAnswerService(
        session,
        FakeRetrieval(),  # type: ignore[arg-type]
        DeterministicLLMProvider(
            model_name="test-answer",
            maximum_context_tokens=current_settings.llm_max_context_tokens,
        ),
        current_settings,
    )
    response = await service.answer(
        workspace.id,
        question="How many annual leave days are provided?",
        retrieval_strategy=RetrievalStrategy.HYBRID_RERANKED,
        document_ids=[],
        rewrite_query=False,
        result_limit=5,
        allow_weak_evidence=None,
        include_debug=True,
    )
    assert response.status == "answered"
    assert "20 days" in response.answer
    assert response.citations[0].chunk_id == stored_chunk.id
    assert response.debug is not None

    history = await service.list_history(workspace.id, limit=20, offset=0, status=None)
    assert history.total == 1
    saved = await service.get_history(workspace.id, response.id)
    assert saved.citations[0].document_title == "Leave Policy"
    await DocumentService(session).soft_delete(workspace.id, document.id)
    saved_after_delete = await service.get_history(workspace.id, response.id)
    assert saved_after_delete.citations[0].chunk_id == stored_chunk.id
    with pytest.raises(Exception) as mismatch:
        await service.get_history(other.id, response.id)
    assert getattr(mismatch.value, "code", None) == "answer_not_found"


@pytest.mark.asyncio
async def test_workspace_crud_duplicate_listing_and_pagination(
    client: httpx.AsyncClient,
) -> None:
    workspace = await create_workspace(client)
    duplicate = await client.post(
        "/api/v1/workspaces",
        json={"name": "Duplicate", "slug": "human-resources"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "duplicate_workspace_slug"

    await create_workspace(client, name="Legal", slug="legal")
    listing = await client.get("/api/v1/workspaces?limit=1&offset=1")
    assert listing.status_code == 200
    assert listing.json()["total"] == 2
    assert len(listing.json()["items"]) == 1

    updated = await client.patch(
        f"/api/v1/workspaces/{workspace['id']}",
        json={"name": "People Operations"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "People Operations"


@pytest.mark.asyncio
async def test_repository_get_by_slug(session: AsyncSession) -> None:
    workspace = Workspace(name="Security", slug="security")
    session.add(workspace)
    await session.commit()
    found = await WorkspaceRepository(session).get_by_slug("security")
    assert found is not None
    assert found.id == workspace.id


@pytest.mark.asyncio
async def test_document_metadata_duplicate_checksum_filters_search_and_soft_delete(
    client: httpx.AsyncClient,
) -> None:
    workspace = await create_workspace(client)
    other_workspace = await create_workspace(client, name="Legal", slug="legal")
    payload = {
        "original_filename": "employee-handbook.pdf",
        "title": "Employee Handbook",
        "file_extension": "pdf",
        "checksum": "sha256-demo",
        "file_size_bytes": 1024,
    }
    created = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        json=payload,
    )
    assert created.status_code == 201
    document = created.json()
    assert document["status"] == "uploaded"

    duplicate = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        json={**payload, "title": "Copy"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "duplicate_document_checksum"

    allowed_elsewhere = await client.post(
        f"/api/v1/workspaces/{other_workspace['id']}/documents",
        json=payload,
    )
    assert allowed_elsewhere.status_code == 201

    by_status = await client.get(f"/api/v1/workspaces/{workspace['id']}/documents?status=uploaded")
    assert by_status.json()["total"] == 1
    by_title = await client.get(f"/api/v1/workspaces/{workspace['id']}/documents?search=Handbook")
    assert by_title.json()["total"] == 1
    by_filename = await client.get(
        f"/api/v1/workspaces/{workspace['id']}/documents?search=employee-handbook"
    )
    assert by_filename.json()["total"] == 1

    fetched = await client.get(f"/api/v1/workspaces/{workspace['id']}/documents/{document['id']}")
    assert fetched.status_code == 200
    assert set(fetched.json()) == {
        "id",
        "workspace_id",
        "original_filename",
        "title",
        "file_extension",
        "mime_type",
        "storage_path",
        "checksum",
        "status",
        "page_count",
        "chunk_count",
        "file_size_bytes",
        "error_message",
        "processing_started_at",
        "processing_completed_at",
        "created_at",
        "updated_at",
    }

    mismatch = await client.get(
        f"/api/v1/workspaces/{other_workspace['id']}/documents/{document['id']}"
    )
    assert mismatch.status_code == 404
    assert mismatch.json()["error"]["code"] == "workspace_document_mismatch"

    deleted = await client.delete(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document['id']}"
    )
    assert deleted.status_code == 204
    listing = await client.get(f"/api/v1/workspaces/{workspace['id']}/documents")
    assert listing.json()["total"] == 0

    recreated = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents",
        json=payload,
    )
    assert recreated.status_code == 201


@pytest.mark.asyncio
async def test_internal_status_transitions_and_timestamps(
    session: AsyncSession,
) -> None:
    workspace = Workspace(name="Operations", slug="operations")
    document = Document(
        workspace=workspace,
        original_filename="operations.pdf",
        title="Operations",
    )
    session.add_all([workspace, document])
    await session.commit()
    service = DocumentService(session)

    processing = await service.update_status(
        workspace.id,
        document.id,
        DocumentStatus.PROCESSING,
    )
    assert processing.processing_started_at is not None
    assert processing.processing_completed_at is None

    failed = await service.update_status(
        workspace.id,
        document.id,
        DocumentStatus.FAILED,
        error_message="Parser failed",
    )
    assert failed.processing_completed_at is not None
    assert failed.error_message == "Parser failed"

    retrying = await service.update_status(
        workspace.id,
        document.id,
        DocumentStatus.PROCESSING,
    )
    assert retrying.processing_completed_at is None
    assert retrying.error_message is None

    ready = await service.update_status(
        workspace.id,
        document.id,
        DocumentStatus.READY,
    )
    assert ready.processing_completed_at is not None
    assert ready.error_message is None


@pytest.mark.asyncio
async def test_document_update_and_pagination(client: httpx.AsyncClient) -> None:
    workspace = await create_workspace(client)
    workspace_id = UUID(str(workspace["id"]))
    for number in range(3):
        response = await client.post(
            f"/api/v1/workspaces/{workspace_id}/documents",
            json={
                "original_filename": f"policy-{number}.pdf",
                "title": f"Policy {number}",
                "checksum": f"checksum-{number}",
            },
        )
        assert response.status_code == 201

    listing = await client.get(f"/api/v1/workspaces/{workspace_id}/documents?limit=2&offset=1")
    assert listing.json()["total"] == 3
    assert len(listing.json()["items"]) == 2

    document_id = listing.json()["items"][0]["id"]
    updated = await client.patch(
        f"/api/v1/workspaces/{workspace_id}/documents/{document_id}",
        json={"title": "Updated Policy"},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Updated Policy"


@pytest.mark.asyncio
async def test_upload_process_chunks_reprocess_and_delete(
    client: httpx.AsyncClient,
    tmp_path: Path,
) -> None:
    workspace = await create_workspace(client)
    workspace_id = str(workspace["id"])
    markdown = (
        b"# Leave Policy\n\nEmployees receive twenty days of leave.\n\n"
        b"## Approval\n\nManagers approve requests."
    )
    uploaded = await client.post(
        f"/api/v1/workspaces/{workspace_id}/documents/upload",
        files={"file": ("leave.md", markdown, "text/markdown")},
    )
    assert uploaded.status_code in (201, 202), uploaded.text
    document = uploaded.json()
    assert document["status"] == "ready"
    assert document["chunk_count"] > 0

    duplicate = await client.post(
        f"/api/v1/workspaces/{workspace_id}/documents/upload",
        files={"file": ("leave.md", markdown, "text/markdown")},
    )
    assert duplicate.status_code == 409

    chunks = await client.get(
        f"/api/v1/workspaces/{workspace_id}/documents/{document['id']}/chunks?limit=1"
    )
    assert chunks.status_code == 200
    assert chunks.json()["total"] == document["chunk_count"]
    assert len(chunks.json()["items"]) == 1
    assert chunks.json()["items"][0]["section_title"] == "Leave Policy"

    reprocessed = await client.post(
        f"/api/v1/workspaces/{workspace_id}/documents/{document['id']}/reprocess"
    )
    assert reprocessed.status_code == 200
    assert reprocessed.json()["chunk_count"] == document["chunk_count"]

    deleted = await client.delete(f"/api/v1/workspaces/{workspace_id}/documents/{document['id']}")
    assert deleted.status_code == 204
    hidden = await client.get(
        f"/api/v1/workspaces/{workspace_id}/documents/{document['id']}/chunks"
    )
    assert hidden.status_code == 404

    pdf_path = tmp_path / "policy.pdf"
    pdf = fitz.open()
    for page_number in range(2):
        page = pdf.new_page()
        page.insert_text((72, 72), f"Policy page {page_number + 1} contains useful text.")
    pdf.save(pdf_path)
    pdf.close()
    pdf_upload = await client.post(
        f"/api/v1/workspaces/{workspace_id}/documents/upload",
        files={"file": ("policy.pdf", pdf_path.read_bytes(), "application/pdf")},
    )
    assert pdf_upload.status_code == 201, pdf_upload.text
    assert pdf_upload.json()["page_count"] == 2


@pytest.mark.asyncio
async def test_same_upload_checksum_allowed_in_another_workspace(
    client: httpx.AsyncClient,
) -> None:
    first = await create_workspace(client)
    second = await create_workspace(client, name="Second", slug="second")
    content = b"POLICY SCOPE\n\nThis policy applies to every employee."
    for workspace in (first, second):
        response = await client.post(
            f"/api/v1/workspaces/{workspace['id']}/documents/upload",
            files={"file": ("scope.txt", content, "text/plain")},
        )
        assert response.status_code in (201, 202), response.text


@pytest.mark.asyncio
async def test_deterministic_indexing_search_isolation_and_cleanup(
    client: httpx.AsyncClient,
) -> None:
    workspace = await create_workspace(client, name="Benefits", slug="benefits")
    other = await create_workspace(client, name="Security", slug="security")
    upload = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/upload",
        files={
            "file": (
                "annual-leave.txt",
                b"Annual leave entitlement is 20 paid days per calendar year.",
                "text/plain",
            )
        },
    )
    assert upload.status_code in (201, 202), upload.text
    document_id = upload.json()["id"]

    indexed = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/index",
        json={"force": False},
    )
    assert indexed.status_code == 200, indexed.text
    assert indexed.json()["indexed_chunks"] == 1

    repeated = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/index",
        json={"force": False},
    )
    assert repeated.json()["skipped_chunks"] == 1

    search = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/search/semantic",
        json={"query": "How much annual leave?", "limit": 5, "document_ids": []},
    )
    assert search.status_code == 200, search.text
    assert search.json()["results"][0]["document_id"] == document_id

    isolated = await client.post(
        f"/api/v1/workspaces/{other['id']}/search/semantic",
        json={"query": "How much annual leave?", "limit": 5, "document_ids": []},
    )
    assert isolated.status_code == 200
    assert isolated.json()["result_count"] == 0

    deleted = await client.delete(f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}")
    assert deleted.status_code == 204
    after_delete = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/search/semantic",
        json={"query": "How much annual leave?", "limit": 5, "document_ids": []},
    )
    assert after_delete.json()["result_count"] == 0


@pytest.mark.asyncio
async def test_keyword_hybrid_reranking_rewrite_compare_and_document_filter(
    client: httpx.AsyncClient,
) -> None:
    workspace = await create_workspace(client, name="Retrieval", slug="retrieval")
    documents: dict[str, str] = {}
    fixtures = {
        "Leave Policy": (
            "leave.txt",
            b"HR-LEAVE-001 Section 4.2. Employees receive 20 days of annual leave.",
        ),
        "Security Policy": (
            "security.txt",
            b"SEC-IR-004 Section 12.3. Incidents must be reported within 24 hours.",
        ),
        "API Manual": (
            "api.txt",
            b"HTTP 429 means too many requests. Product model Gateway-X200.",
        ),
    }
    for title, (filename, content) in fixtures.items():
        uploaded = await client.post(
            f"/api/v1/workspaces/{workspace['id']}/documents/upload",
            data={"title": title},
            files={"file": (filename, content, "text/plain")},
        )
        assert uploaded.status_code in (201, 202), uploaded.text
        document_id = uploaded.json()["id"]
        documents[title] = document_id
        indexed = await client.post(
            f"/api/v1/workspaces/{workspace['id']}/documents/{document_id}/index",
            json={"force": False},
        )
        assert indexed.status_code == 200, indexed.text

    keyword = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/search/keyword",
        json={"query": "HTTP 429", "limit": 3},
    )
    assert keyword.status_code == 200, keyword.text
    assert keyword.json()["results"][0]["document_title"] == "API Manual"
    assert keyword.json()["results"][0]["keyword_score"] is not None

    hybrid = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/search",
        json={"query": "Section 12.3", "strategy": "hybrid", "limit": 3},
    )
    assert hybrid.status_code == 200, hybrid.text
    assert hybrid.json()["results"][0]["document_title"] == "Security Policy"

    reranked = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/search",
        json={
            "query": "Can you please tell me what vacation employees receive?",
            "strategy": "hybrid_reranked",
            "limit": 3,
            "rewrite_query": True,
        },
    )
    assert reranked.status_code == 200, reranked.text
    assert reranked.json()["query_rewritten"] is True
    assert reranked.json()["results"][0]["document_title"] == "Leave Policy"
    assert reranked.json()["results"][0]["reranker_score"] is not None
    assert reranked.json()["evidence_status"] in {
        "sufficient",
        "weak",
        "insufficient",
    }

    filtered = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/search",
        json={
            "query": "HTTP 429",
            "strategy": "hybrid",
            "limit": 3,
            "document_ids": [documents["Leave Policy"]],
        },
    )
    assert filtered.status_code == 200
    assert all(
        item["document_id"] == documents["Leave Policy"] for item in filtered.json()["results"]
    )

    compared = await client.post(
        f"/api/v1/workspaces/{workspace['id']}/search/compare",
        json={"query": "Gateway-X200", "limit": 3},
    )
    assert compared.status_code == 200, compared.text
    assert {item["strategy"] for item in compared.json()["comparisons"]} == {
        "semantic",
        "keyword",
        "hybrid",
        "hybrid_reranked",
    }

    settings = get_settings()
    settings.enable_debug_endpoints = False
    try:
        disabled = await client.post(
            f"/api/v1/workspaces/{workspace['id']}/search/compare",
            json={"query": "HTTP 429", "limit": 3},
        )
        assert disabled.status_code == 404
        assert disabled.json()["error"]["code"] == "debug_endpoint_disabled"
    finally:
        settings.enable_debug_endpoints = True
