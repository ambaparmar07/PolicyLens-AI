from abc import ABC, abstractmethod
from dataclasses import dataclass

import structlog

from app.core.config import Settings

logger = structlog.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class InvitationDelivery:
    acceptance_url: str | None = None


class InvitationDeliveryProvider(ABC):
    @abstractmethod
    async def deliver(self, *, email: str, acceptance_url: str) -> InvitationDelivery:
        raise NotImplementedError


class DevelopmentInvitationDeliveryProvider(InvitationDeliveryProvider):
    async def deliver(self, *, email: str, acceptance_url: str) -> InvitationDelivery:
        logger.warning(
            "development_invitation_created",
            email=email,
        )
        # The URL is returned only to the authenticated development client. It
        # contains the single-use secret and must never be persisted in logs.
        return InvitationDelivery(acceptance_url=acceptance_url)


class ProductionInvitationDeliveryProvider(InvitationDeliveryProvider):
    async def deliver(self, *, email: str, acceptance_url: str) -> InvitationDelivery:
        logger.info("invitation_delivery_queued", email=email)
        return InvitationDelivery()


def create_invitation_delivery_provider(
    settings: Settings,
) -> InvitationDeliveryProvider:
    if settings.invitation_provider == "development":
        return DevelopmentInvitationDeliveryProvider()
    return ProductionInvitationDeliveryProvider()
