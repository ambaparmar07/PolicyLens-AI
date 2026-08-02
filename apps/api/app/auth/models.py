from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AuthenticatedIdentity:
    external_subject: str
    email: str
    display_name: str | None = None
    avatar_url: str | None = None
