import os
from collections.abc import AsyncIterator
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from alembic import command
from alembic.config import Config
from app.core.config import Settings, get_settings
from app.db.session import get_db_session
from app.main import app
from app.models.identity import User
from app.models.workspace import Workspace

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="TEST_DATABASE_URL is required for PostgreSQL authorization tests",
)


@pytest.fixture(scope="module", autouse=True)
def migrated_database() -> None:
    if TEST_DATABASE_URL:
        command.upgrade(Config(str(Path(__file__).parents[2] / "alembic.ini")), "head")


@pytest_asyncio.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    if not TEST_DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is required")
    engine = create_async_engine(
        TEST_DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://", 1),
        pool_pre_ping=True,
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    async with sessions() as cleanup:
        await cleanup.execute(delete(Workspace))
        await cleanup.execute(delete(User))
        await cleanup.commit()

    async def override_session() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session

    auth_settings = Settings(
        _env_file=None,
        environment="test",
        auth_provider="development",
        auth_required=True,
        auth_development_enabled=True,
        database_url=TEST_DATABASE_URL,
    )
    app.dependency_overrides[get_db_session] = override_session
    app.dependency_overrides[get_settings] = lambda: auth_settings
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
        yield api
    app.dependency_overrides.clear()
    await engine.dispose()


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_identity_membership_invitation_and_authorization_flow(
    client: httpx.AsyncClient,
) -> None:
    assert (
        await client.get(
            "/api/v1/users/me", headers={"Authorization": "Bearer invalid-token"}
        )
    ).status_code == 401

    owner = await client.get("/api/v1/users/me", headers=auth("dev-owner"))
    assert owner.status_code == 200
    assert owner.json()["email"] == "owner@example.com"

    slug = f"auth-{uuid4().hex[:10]}"
    created = await client.post(
        "/api/v1/workspaces",
        headers=auth("dev-owner"),
        json={"name": "Authorization Test", "slug": slug},
    )
    assert created.status_code == 201, created.text
    workspace_id = created.json()["id"]

    members = await client.get(
        f"/api/v1/workspaces/{workspace_id}/members",
        headers=auth("dev-owner"),
    )
    assert members.status_code == 200
    owner_membership = members.json()["items"][0]
    assert owner_membership["role"] == "owner"
    assert owner_membership["status"] == "active"

    invitation = await client.post(
        f"/api/v1/workspaces/{workspace_id}/invitations",
        headers=auth("dev-owner"),
        json={"email": "viewer@example.com", "role": "viewer"},
    )
    assert invitation.status_code == 201, invitation.text
    acceptance_url = invitation.json()["acceptance_url"]
    assert acceptance_url
    token = parse_qs(urlparse(acceptance_url).query)["token"][0]

    await client.get("/api/v1/users/me", headers=auth("dev-viewer"))
    accepted = await client.post(
        "/api/v1/invitations/accept",
        headers=auth("dev-viewer"),
        json={"token": token},
    )
    assert accepted.status_code == 200, accepted.text
    replay = await client.post(
        "/api/v1/invitations/accept",
        headers=auth("dev-viewer"),
        json={"token": token},
    )
    assert replay.status_code == 409

    member_invitation = await client.post(
        f"/api/v1/workspaces/{workspace_id}/invitations",
        headers=auth("dev-owner"),
        json={"email": "member@example.com", "role": "member"},
    )
    member_token = parse_qs(urlparse(member_invitation.json()["acceptance_url"]).query)["token"][0]
    assert (
        await client.post(
            "/api/v1/invitations/accept",
            headers=auth("dev-viewer"),
            json={"token": member_token},
        )
    ).status_code == 403
    await client.get("/api/v1/users/me", headers=auth("dev-member"))
    assert (
        await client.post(
            "/api/v1/invitations/accept",
            headers=auth("dev-member"),
            json={"token": member_token},
        )
    ).status_code == 200
    assert (
        await client.get(
            f"/api/v1/workspaces/{workspace_id}/members",
            headers=auth("dev-member"),
        )
    ).status_code == 403
    assert (
        await client.post(
            f"/api/v1/workspaces/{workspace_id}/documents",
            headers=auth("dev-member"),
            json={"original_filename": "member.txt", "title": "Member document"},
        )
    ).status_code == 201
    assert (
        await client.post(
            f"/api/v1/workspaces/{workspace_id}/invitations",
            headers=auth("dev-viewer"),
            json={"email": "nobody@example.com", "role": "viewer"},
        )
    ).status_code == 403

    assert (
        await client.get(
            f"/api/v1/workspaces/{workspace_id}/documents",
            headers=auth("dev-viewer"),
        )
    ).status_code == 200
    assert (
        await client.post(
            f"/api/v1/workspaces/{workspace_id}/documents",
            headers=auth("dev-viewer"),
            json={"original_filename": "forged.txt", "title": "Forged role"},
        )
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/evaluations/runs",
            headers=auth("dev-viewer"),
            json={"workspace_id": workspace_id, "suite": "security"},
        )
    ).status_code == 403

    members = await client.get(
        f"/api/v1/workspaces/{workspace_id}/members",
        headers=auth("dev-owner"),
    )
    viewer_membership = next(
        item for item in members.json()["items"] if item["user"]["email"].startswith("viewer@")
    )
    suspended = await client.patch(
        f"/api/v1/workspaces/{workspace_id}/members/{viewer_membership['id']}",
        headers=auth("dev-owner"),
        json={"status": "suspended"},
    )
    assert suspended.status_code == 200
    assert (
        await client.get(f"/api/v1/workspaces/{workspace_id}", headers=auth("dev-viewer"))
    ).status_code == 403
    assert (
        await client.patch(
            f"/api/v1/workspaces/{workspace_id}/members/{viewer_membership['id']}",
            headers=auth("dev-owner"),
            json={"status": "active"},
        )
    ).status_code == 200

    final_owner = await client.delete(
        f"/api/v1/workspaces/{workspace_id}/members/{owner_membership['id']}",
        headers=auth("dev-owner"),
    )
    assert final_owner.status_code == 409

    another = await client.post(
        "/api/v1/workspaces",
        headers=auth("dev-admin"),
        json={"name": "Isolated", "slug": f"isolated-{uuid4().hex[:10]}"},
    )
    assert another.status_code == 201
    assert (
        await client.get(
            f"/api/v1/workspaces/{another.json()['id']}",
            headers=auth("dev-viewer"),
        )
    ).status_code == 404
    foreign_document = await client.post(
        f"/api/v1/workspaces/{another.json()['id']}/documents",
        headers=auth("dev-admin"),
        json={"original_filename": "private.txt", "title": "Private document"},
    )
    assert foreign_document.status_code == 201
    assert (
        await client.get(
            f"/api/v1/workspaces/{workspace_id}/documents/{foreign_document.json()['id']}",
            headers=auth("dev-viewer"),
        )
    ).status_code == 404
    foreign_conversation = await client.post(
        f"/api/v1/workspaces/{another.json()['id']}/conversations",
        headers=auth("dev-admin"),
        json={"title": "Private conversation"},
    )
    assert foreign_conversation.status_code == 201
    assert (
        await client.get(
            f"/api/v1/workspaces/{workspace_id}/conversations/{foreign_conversation.json()['id']}",
            headers=auth("dev-viewer"),
        )
    ).status_code == 404

    audit = await client.get(
        f"/api/v1/workspaces/{workspace_id}/audit-events",
        headers=auth("dev-owner"),
    )
    assert audit.status_code == 200
    actions = {item["action"] for item in audit.json()}
    assert {"workspace.create", "invitation.create", "invitation.accept"} <= actions


@pytest.mark.asyncio
async def test_document_download_authorization(client: httpx.AsyncClient) -> None:
    # Create workspace
    workspace = await client.post(
        "/api/v1/workspaces",
        headers=auth("dev-owner"),
        json={"name": "Download Auth Test", "slug": f"dl-{uuid4().hex[:10]}"},
    )
    assert workspace.status_code == 201
    workspace_id = workspace.json()["id"]

    # Create document
    doc = await client.post(
        f"/api/v1/workspaces/{workspace_id}/documents",
        headers=auth("dev-owner"),
        json={"original_filename": "secret.txt", "title": "Secret Doc", "checksum": "chk-secret"},
    )
    assert doc.status_code == 201
    doc_id = doc.json()["id"]

    # Try to download as owner (should not return 403 Forbidden; might return 404 or 200 depending on storage file existence)
    res_owner = await client.get(
        f"/api/v1/workspaces/{workspace_id}/documents/{doc_id}/download",
        headers=auth("dev-owner"),
    )
    assert res_owner.status_code in (200, 404)
    assert res_owner.status_code != 403

    # Try to download as unauthorized user
    res_unauth = await client.get(
        f"/api/v1/workspaces/{workspace_id}/documents/{doc_id}/download",
        headers={"Authorization": "Bearer dev-viewer"},
    )
    assert res_unauth.status_code == 403
