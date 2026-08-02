from __future__ import annotations

import re
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import AuthenticatedIdentity
from app.core.exceptions import InvalidTokenError, UserDeletedError, UserSuspendedError
from app.models.identity import User, UserStatus
from app.repositories.identity import UserRepository

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normalize_email(value: str) -> str:
    normalized = value.strip().casefold()
    if len(normalized) > 320 or not EMAIL_PATTERN.fullmatch(normalized):
        raise InvalidTokenError
    return normalized


class UserService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UserRepository(session)

    async def synchronize(self, identity: AuthenticatedIdentity) -> User:
        email = normalize_email(identity.email)
        user = await self._users.get_by_subject(identity.external_subject)
        if user is None:
            conflicting = await self._users.get_by_email(email)
            if conflicting is not None:
                raise InvalidTokenError
            user = await self._users.create(
                external_subject=identity.external_subject,
                email=email,
                display_name=identity.display_name,
                avatar_url=identity.avatar_url,
                last_login_at=datetime.now(UTC),
            )
        else:
            if user.status == UserStatus.SUSPENDED:
                raise UserSuspendedError
            if user.status == UserStatus.DELETED:
                raise UserDeletedError
            # Subject is authoritative. Email changes are deliberately not applied
            # automatically because they may collide with invitations or another user.
            user.display_name = identity.display_name or user.display_name
            user.avatar_url = identity.avatar_url or user.avatar_url
            user.last_login_at = datetime.now(UTC)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            raise InvalidTokenError from exc
        return user
