from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.conversation import (
    Conversation,
    ConversationMessage,
    ConversationStatus,
    MessageStatus,
)
from app.models.document import Document, DocumentStatus


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        workspace_id: UUID,
        title: str,
        default_retrieval_strategy: str,
        query_rewrite_enabled: bool,
        document_ids: list[UUID],
        created_by_user_id: UUID | None = None,
    ) -> Conversation:
        conversation = Conversation(
            workspace_id=workspace_id,
            title=title,
            default_retrieval_strategy=default_retrieval_strategy,
            query_rewrite_enabled=query_rewrite_enabled,
            document_filter_json=[str(item) for item in document_ids],
            created_by_user_id=created_by_user_id,
        )
        self._session.add(conversation)
        await self._session.flush()
        await self._session.refresh(conversation)
        return conversation

    async def get_by_id(
        self,
        conversation_id: UUID,
        *,
        include_deleted: bool = False,
        with_messages: bool = False,
    ) -> Conversation | None:
        statement = select(Conversation).where(Conversation.id == conversation_id)
        if not include_deleted:
            statement = statement.where(Conversation.status != ConversationStatus.DELETED)
        if with_messages:
            statement = statement.options(selectinload(Conversation.messages))
        result = await self._session.execute(statement)
        return result.scalar_one_or_none()

    async def get_for_update(self, conversation_id: UUID) -> Conversation | None:
        result = await self._session.execute(
            select(Conversation).where(Conversation.id == conversation_id).with_for_update()
        )
        return result.scalar_one_or_none()

    async def list_by_workspace(
        self, workspace_id: UUID, *, limit: int, offset: int
    ) -> tuple[list[Conversation], int]:
        filters = (
            Conversation.workspace_id == workspace_id,
            Conversation.status != ConversationStatus.DELETED,
        )
        latest_preview = (
            select(ConversationMessage.content)
            .where(
                ConversationMessage.conversation_id == Conversation.id,
                ConversationMessage.status == MessageStatus.COMPLETED,
            )
            .order_by(ConversationMessage.sequence_number.desc())
            .limit(1)
            .correlate(Conversation)
            .scalar_subquery()
        )
        result = await self._session.execute(
            select(Conversation, latest_preview.label("latest_message_preview"))
            .where(*filters)
            .order_by(
                Conversation.last_message_at.desc().nullslast(),
                Conversation.created_at.desc(),
            )
            .limit(limit)
            .offset(offset)
        )
        total = await self._session.scalar(
            select(func.count()).select_from(Conversation).where(*filters)
        )
        conversations: list[Conversation] = []
        for conversation, preview in result:
            conversation._latest_message_preview = (  # noqa: SLF001
                preview[:160] if preview else None
            )
            conversations.append(conversation)
        return conversations, total or 0

    async def update(self, conversation: Conversation, values: dict[str, object]) -> Conversation:
        for name, value in values.items():
            setattr(conversation, name, value)
        await self._session.flush()
        await self._session.refresh(conversation)
        return conversation

    async def update_last_message_at(self, conversation: Conversation) -> None:
        conversation.last_message_at = datetime.now(UTC)
        await self._session.flush()

    async def validate_document_filters(self, workspace_id: UUID, document_ids: list[UUID]) -> bool:
        if not document_ids:
            return True
        count = await self._session.scalar(
            select(func.count())
            .select_from(Document)
            .where(
                Document.id.in_(document_ids),
                Document.workspace_id == workspace_id,
                Document.status != DocumentStatus.DELETED,
            )
        )
        return count == len(set(document_ids))
