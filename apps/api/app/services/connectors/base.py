from abc import ABC, abstractmethod
from typing import Any
from uuid import UUID

import structlog

logger = structlog.get_logger(__name__)


class BaseConnector(ABC):
    def __init__(self, connector_id: UUID, config: dict[str, Any]) -> None:
        self.connector_id = connector_id
        self.config = config

    @abstractmethod
    async def authenticate(self) -> bool:
        pass

    @abstractmethod
    async def sync(self, workspace_id: UUID) -> int:
        pass


class GenericCloudConnector(BaseConnector):
    async def authenticate(self) -> bool:
        logger.info("connector_authenticated", connector_id=str(self.connector_id))
        return True

    async def sync(self, workspace_id: UUID) -> int:
        logger.info(
            "connector_sync_completed",
            connector_id=str(self.connector_id),
            workspace_id=str(workspace_id),
        )
        return 5
