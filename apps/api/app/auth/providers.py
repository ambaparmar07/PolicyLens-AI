from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod

import jwt
from jwt import (
    ExpiredSignatureError,
    InvalidAudienceError,
    InvalidIssuerError,
    InvalidSignatureError,
    InvalidTokenError,
    PyJWKClient,
)
from jwt.exceptions import PyJWKClientError, PyJWKError

from app.auth.models import AuthenticatedIdentity
from app.core.config import Settings
from app.core.exceptions import (
    AuthenticationConfigurationError,
    DevelopmentAuthenticationDisabledError,
    ExpiredTokenError,
)
from app.core.exceptions import (
    InvalidTokenError as ApplicationInvalidTokenError,
)
from app.services.identity import normalize_email


class IdentityProvider(ABC):
    @abstractmethod
    async def validate_access_token(self, token: str) -> AuthenticatedIdentity:
        raise NotImplementedError


class DevelopmentIdentityProvider(IdentityProvider):
    IDENTITIES = {
        "dev-owner": AuthenticatedIdentity(
            "dev-owner", "owner@example.com", "Development Owner"
        ),
        "dev-admin": AuthenticatedIdentity(
            "dev-admin", "admin@example.com", "Development Admin"
        ),
        "dev-member": AuthenticatedIdentity(
            "dev-member", "member@example.com", "Development Member"
        ),
        "dev-viewer": AuthenticatedIdentity(
            "dev-viewer", "viewer@example.com", "Development Viewer"
        ),
    }

    def __init__(self, settings: Settings) -> None:
        if not settings.auth_development_enabled:
            raise DevelopmentAuthenticationDisabledError

    async def validate_access_token(self, token: str) -> AuthenticatedIdentity:
        identity = self.IDENTITIES.get(token)
        if identity is None:
            raise ApplicationInvalidTokenError
        return identity


class OIDCIdentityProvider(IdentityProvider):
    def __init__(self, settings: Settings) -> None:
        if not (
            settings.auth_jwt_jwks_url
            and settings.auth_jwt_issuer
            and settings.auth_jwt_audience
        ):
            raise AuthenticationConfigurationError
        self._settings = settings
        self._jwks = PyJWKClient(str(settings.auth_jwt_jwks_url))

    async def validate_access_token(self, token: str) -> AuthenticatedIdentity:
        try:
            signing_key = await asyncio.to_thread(self._jwks.get_signing_key_from_jwt, token)
            claims = await asyncio.to_thread(
                jwt.decode,
                token,
                signing_key.key,
                algorithms=self._settings.auth_allowed_algorithms,
                audience=self._settings.auth_jwt_audience,
                issuer=self._settings.auth_jwt_issuer,
                leeway=self._settings.auth_clock_skew_seconds,
                options={"require": ["exp", "iat", "sub"]},
            )
        except ExpiredSignatureError as exc:
            raise ExpiredTokenError from exc
        except (
            InvalidAudienceError,
            InvalidIssuerError,
            InvalidSignatureError,
            InvalidTokenError,
            PyJWKClientError,
            PyJWKError,
        ) as exc:
            raise ApplicationInvalidTokenError from exc
        subject = claims.get(self._settings.auth_external_subject_claim)
        email = claims.get(self._settings.auth_email_claim)
        if not isinstance(subject, str) or not subject:
            raise ApplicationInvalidTokenError
        if not isinstance(email, str) or not email:
            raise ApplicationInvalidTokenError
        name = claims.get(self._settings.auth_name_claim)
        avatar = claims.get("picture")
        return AuthenticatedIdentity(
            external_subject=subject,
            email=normalize_email(email),
            display_name=name if isinstance(name, str) else None,
            avatar_url=avatar if isinstance(avatar, str) else None,
        )


def create_identity_provider(settings: Settings) -> IdentityProvider:
    if settings.auth_provider == "development":
        return DevelopmentIdentityProvider(settings)
    if settings.auth_provider == "oidc":
        return OIDCIdentityProvider(settings)
    raise AuthenticationConfigurationError
