from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.conversations.title import sanitize_conversation_title
from app.core.config import Settings
from app.core.exceptions import (
    ConversationNotFoundError,
    InvalidConversationDocumentFilterError,
    InvalidConversationStatusTransitionError,
    WorkspaceNotFoundError,
)
from app.models.conversation import Conversation, ConversationStatus
from app.repositories.conversation import ConversationRepository
from app.repositories.workspace import WorkspaceRepository
from app.schemas.conversation import (
    ConversationCreate,
    ConversationListResponse,
    ConversationResponse,
    ConversationUpdate,
)
from app.services.conversation_status import validate_conversation_status_transition


class ConversationService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._repository = ConversationRepository(session)

    async def create(
        self,
        workspace_id: UUID,
        payload: ConversationCreate,
        *,
        created_by_user_id: UUID | None = None,
    ) -> Conversation:
        await self._ensure_workspace(workspace_id)
        await self.validate_document_filters(workspace_id, payload.document_ids)
        title = sanitize_conversation_title(
            payload.title or "New conversation",
            self._settings.conversation_max_title_characters,
        )
        conversation = await self._repository.create(
            workspace_id=workspace_id,
            title=title,
            default_retrieval_strategy=payload.default_retrieval_strategy.value,
            query_rewrite_enabled=payload.query_rewrite_enabled,
            document_ids=payload.document_ids,
            created_by_user_id=created_by_user_id,
        )
        await self._session.commit()
        return conversation

    async def get(
        self,
        workspace_id: UUID,
        conversation_id: UUID,
        *,
        include_deleted: bool = False,
        with_messages: bool = False,
    ) -> Conversation:
        conversation = await self._repository.get_by_id(
            conversation_id,
            include_deleted=include_deleted,
            with_messages=with_messages,
        )
        if conversation is None or conversation.workspace_id != workspace_id:
            raise ConversationNotFoundError
        return conversation

    async def list(
        self, workspace_id: UUID, *, limit: int, offset: int
    ) -> ConversationListResponse:
        await self._ensure_workspace(workspace_id)
        items, total = await self._repository.list_by_workspace(
            workspace_id, limit=limit, offset=offset
        )
        return ConversationListResponse(
            items=[self.to_response(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def update(
        self,
        workspace_id: UUID,
        conversation_id: UUID,
        payload: ConversationUpdate,
    ) -> Conversation:
        conversation = await self.get(workspace_id, conversation_id, include_deleted=True)
        values: dict[str, object] = {}
        if payload.title is not None:
            values["title"] = sanitize_conversation_title(
                payload.title, self._settings.conversation_max_title_characters
            )
        if payload.status is not None:
            validate_conversation_status_transition(conversation.status, payload.status)
            if (
                conversation.status is ConversationStatus.ARCHIVED
                and payload.status is ConversationStatus.ACTIVE
                and not self._settings.conversation_allow_archived_reopen
            ):
                raise InvalidConversationStatusTransitionError(
                    ConversationStatus.ARCHIVED.value,
                    ConversationStatus.ACTIVE.value,
                )
            values["status"] = payload.status
        if payload.default_retrieval_strategy is not None:
            values["default_retrieval_strategy"] = payload.default_retrieval_strategy.value
        if payload.query_rewrite_enabled is not None:
            values["query_rewrite_enabled"] = payload.query_rewrite_enabled
        if payload.document_ids is not None:
            await self.validate_document_filters(workspace_id, payload.document_ids)
            values["document_filter_json"] = [str(item) for item in payload.document_ids]
        updated = await self._repository.update(conversation, values)
        await self._session.commit()
        return updated

    async def soft_delete(self, workspace_id: UUID, conversation_id: UUID) -> None:
        conversation = await self.get(workspace_id, conversation_id, include_deleted=True)
        validate_conversation_status_transition(conversation.status, ConversationStatus.DELETED)
        await self._repository.update(conversation, {"status": ConversationStatus.DELETED})
        await self._session.commit()

    async def validate_document_filters(self, workspace_id: UUID, document_ids: list[UUID]) -> None:
        if not await self._repository.validate_document_filters(workspace_id, document_ids):
            raise InvalidConversationDocumentFilterError

    async def _ensure_workspace(self, workspace_id: UUID) -> None:
        if await WorkspaceRepository(self._session).get_by_id(workspace_id) is None:
            raise WorkspaceNotFoundError

    @staticmethod
    def to_response(conversation: Conversation) -> ConversationResponse:
        return ConversationResponse(
            id=conversation.id,
            workspace_id=conversation.workspace_id,
            title=conversation.title,
            status=conversation.status,
            default_retrieval_strategy=conversation.default_retrieval_strategy,
            query_rewrite_enabled=conversation.query_rewrite_enabled,
            document_ids=[UUID(value) for value in conversation.document_filter_json],
            last_message_at=conversation.last_message_at,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            latest_message_preview=getattr(conversation, "_latest_message_preview", None),
        )
