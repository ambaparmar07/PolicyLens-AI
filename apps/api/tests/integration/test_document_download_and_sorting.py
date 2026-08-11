from pathlib import Path
from uuid import uuid4

import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.models.document import Document, DocumentStatus
from app.models.identity import User
from app.models.workspace import Workspace
from app.storage.local import LocalFileStorage


@pytest.mark.asyncio
async def test_document_download_and_sorting(
    async_client: AsyncClient,
    test_user: User,
    test_workspace: Workspace,
    db_session,
):
    settings = get_settings()
    storage = LocalFileStorage(settings.upload_directory)

    # 1. Create file 1 in storage & DB
    doc1_id = uuid4()
    rel_path1 = f"{test_workspace.id}/{doc1_id}/doc_alpha.txt"
    content1 = b"Alpha document contents"

    async def chunks1():
        yield content1

    await storage.save(rel_path1, chunks1())

    doc1 = Document(
        id=doc1_id,
        workspace_id=test_workspace.id,
        original_filename="doc_alpha.txt",
        title="Alpha Policy Document",
        file_extension=".txt",
        mime_type="text/plain",
        created_by_user_id=test_user.id,
        storage_path=rel_path1,
        checksum="checksum_alpha",
        file_size_bytes=100,
        status=DocumentStatus.READY,
    )

    # 2. Create file 2 in storage & DB
    doc2_id = uuid4()
    rel_path2 = f"{test_workspace.id}/{doc2_id}/doc_beta.txt"
    content2 = b"Beta document contents with more bytes"

    async def chunks2():
        yield content2

    await storage.save(rel_path2, chunks2())

    doc2 = Document(
        id=doc2_id,
        workspace_id=test_workspace.id,
        original_filename="doc_beta.txt",
        title="Beta Policy Document",
        file_extension=".txt",
        mime_type="text/plain",
        created_by_user_id=test_user.id,
        storage_path=rel_path2,
        checksum="checksum_beta",
        file_size_bytes=500,
        status=DocumentStatus.READY,
    )

    db_session.add_all([doc1, doc2])
    await db_session.commit()

    # 3. Test Download Endpoint
    headers = {"Authorization": f"Bearer {test_user.id}"}
    response = await async_client.get(
        f"/api/v1/workspaces/{test_workspace.id}/documents/{doc1_id}/download",
        headers=headers,
    )
    assert response.status_code == 200
    assert response.content == content1
    assert "attachment; filename*=utf-8''doc_alpha.txt" in response.headers.get("content-disposition", "") or "doc_alpha.txt" in response.headers.get("content-disposition", "")

    # 4. Test Sorting by title ASC
    list_response = await async_client.get(
        f"/api/v1/workspaces/{test_workspace.id}/documents?sort_by=title&order=asc",
        headers=headers,
    )
    assert list_response.status_code == 200
    data = list_response.json()
    items = data["items"]
    assert len(items) >= 2
    titles = [item["title"] for item in items]
    assert titles == sorted(titles)

    # 5. Test Sorting by file_size_bytes DESC
    list_desc_response = await async_client.get(
        f"/api/v1/workspaces/{test_workspace.id}/documents?sort_by=file_size_bytes&order=desc",
        headers=headers,
    )
    assert list_desc_response.status_code == 200
    items_desc = list_desc_response.json()["items"]
    sizes = [item["file_size_bytes"] for item in items_desc]
    assert sizes == sorted(sizes, reverse=True)
