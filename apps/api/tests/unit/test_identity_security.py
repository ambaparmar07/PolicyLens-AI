from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import jwt
import pytest
from pydantic import ValidationError

from app.auth.permissions import Permission, has_permission
from app.auth.providers import DevelopmentIdentityProvider, OIDCIdentityProvider
from app.auth.security import is_safe_redirect
from app.core.config import Settings
from app.core.exceptions import ExpiredTokenError, InvalidRoleTransitionError, InvalidTokenError
from app.models.identity import MembershipStatus, WorkspaceRole
from app.services.audit import sanitize_audit_metadata
from app.services.identity import normalize_email
from app.services.membership import (
    hash_invitation_token,
    validate_membership_transition,
)


def settings(**values: object) -> Settings:
    return Settings(
        _env_file=None,
        auth_required=False,
        database_url="postgresql://test:test@localhost/test",
        **values,
    )


def test_email_normalization() -> None:
    assert normalize_email(" Owner@Example.COM ") == "owner@example.com"
    with pytest.raises(InvalidTokenError):
        normalize_email("not-an-email")


def test_role_permissions_deny_viewer_mutations() -> None:
    assert has_permission(WorkspaceRole.OWNER, Permission.WORKSPACE_DELETE)
    assert has_permission(WorkspaceRole.MEMBER, Permission.DOCUMENT_UPLOAD)
    assert has_permission(WorkspaceRole.VIEWER, Permission.DOCUMENT_READ)
    assert not has_permission(WorkspaceRole.VIEWER, Permission.DOCUMENT_UPLOAD)
    assert not has_permission(WorkspaceRole.ADMIN, Permission.WORKSPACE_DELETE)


def test_development_auth_is_rejected_in_production() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            APP_ENVIRONMENT="production",
            auth_provider="development",
            auth_required=True,
            auth_development_enabled=True,
            database_url="postgresql://test:test@localhost/test",
        )


def test_unsigned_algorithms_and_insecure_production_jwks_are_rejected() -> None:
    with pytest.raises(ValidationError):
        settings(auth_jwt_algorithms="none")
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            APP_ENVIRONMENT="production",
            auth_provider="oidc",
            auth_required=True,
            auth_jwt_issuer="https://issuer.example",
            auth_jwt_audience="policylens",
            auth_jwt_jwks_url="http://issuer.example/jwks",
            database_url="postgresql://test:test@localhost/test",
        )


@pytest.mark.asyncio
async def test_development_provider_accepts_only_known_users() -> None:
    provider = DevelopmentIdentityProvider(
        settings(auth_provider="development", auth_development_enabled=True)
    )
    assert (await provider.validate_access_token("dev-owner")).email == "owner@example.com"
    with pytest.raises(InvalidTokenError):
        await provider.validate_access_token("forged")


@pytest.mark.asyncio
async def test_oidc_validates_signature_issuer_audience_and_expiry() -> None:
    secret = "test-secret-at-least-32-bytes-long"
    with patch.dict("os.environ", {"AUTH_JWT_ISSUER": "", "AUTH_JWT_AUDIENCE": ""}, clear=False):
        config = settings(
            auth_provider="oidc",
            auth_jwt_issuer="https://issuer.example",
            auth_jwt_audience="policylens",
            auth_jwt_jwks_url="https://issuer.example/jwks",
            auth_jwt_algorithms="HS256",
        )
    provider = OIDCIdentityProvider(config)
    provider._jwks = SimpleNamespace(  # type: ignore[assignment]
        get_signing_key_from_jwt=lambda _token: SimpleNamespace(key=secret)
    )
    now = datetime.now(UTC)
    claims = {
        "sub": "subject-1",
        "email": "user@example.com",
        "iss": "https://issuer.example",
        "aud": "policylens",
        "iat": now,
        "exp": now + timedelta(minutes=5),
    }
    token = jwt.encode(claims, secret, algorithm="HS256")
    assert (await provider.validate_access_token(token)).external_subject == "subject-1"
    wrong = jwt.encode(claims, "different-secret-at-least-32-bytes", algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        await provider.validate_access_token(wrong)
    expired = jwt.encode(
        {**claims, "iat": now - timedelta(minutes=10), "exp": now - timedelta(minutes=5)},
        secret,
        algorithm="HS256",
    )
    with pytest.raises(ExpiredTokenError):
        await provider.validate_access_token(expired)
    wrong_issuer = jwt.encode({**claims, "iss": "https://wrong.example"}, secret, algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        await provider.validate_access_token(wrong_issuer)
    wrong_audience = jwt.encode({**claims, "aud": "another-api"}, secret, algorithm="HS256")
    with pytest.raises(InvalidTokenError):
        await provider.validate_access_token(wrong_audience)
    unsupported_algorithm = jwt.encode(claims, secret, algorithm="HS384")
    with pytest.raises(InvalidTokenError):
        await provider.validate_access_token(unsupported_algorithm)


def test_membership_transitions_are_deny_by_default() -> None:
    validate_membership_transition(MembershipStatus.ACTIVE, MembershipStatus.SUSPENDED)
    validate_membership_transition(MembershipStatus.SUSPENDED, MembershipStatus.ACTIVE)
    with pytest.raises(InvalidRoleTransitionError):
        validate_membership_transition(MembershipStatus.REMOVED, MembershipStatus.ACTIVE)


def test_invitation_hash_is_stable_and_does_not_contain_token() -> None:
    token = "a" * 64
    digest = hash_invitation_token(token)
    assert digest == hash_invitation_token(token)
    assert token not in digest
    assert len(digest) == 64


def test_redirect_and_audit_sanitization() -> None:
    assert is_safe_redirect("http://localhost:3000/invitations/accept", "http://localhost:3000")
    assert not is_safe_redirect("https://evil.example", "http://localhost:3000")
    metadata = sanitize_audit_metadata(
        {
            "token": "secret",
            "action": "invite",
            "content": "document",
            "nested": {"authorization": "Bearer secret", "role": "viewer"},
        }
    )
    assert metadata == {"action": "invite", "nested": {"role": "viewer"}}
