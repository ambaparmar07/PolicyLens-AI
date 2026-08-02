from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import (
    ConversationMessage,
    MessageRole,
    MessageStatus,
)


class ConversationMessageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_next_sequence_number(self, conversation_id: UUID) -> int:
        maximum = await self._session.scalar(
            select(func.max(ConversationMessage.sequence_number)).where(
                ConversationMessage.conversation_id == conversation_id
            )
        )
        return (maximum if maximum is not None else -1) + 1

    async def create_user_message(
        self,
        *,
        conversation_id: UUID,
        workspace_id: UUID,
        content: str,
        sequence_number: int,
        token_count: int,
        idempotency_key: str | None,
    ) -> ConversationMessage:
        message = ConversationMessage(
            conversation_id=conversation_id,
            workspace_id=workspace_id,
            role=MessageRole.USER,
            status=MessageStatus.COMPLETED,
            content=content,
            sequence_number=sequence_number,
            token_count=token_count,
            idempotency_key=idempotency_key,
        )
        self._session.add(message)
        await self._session.flush()
        return message

    async def create_processing_assistant_message(
        self,
        *,
        conversation_id: UUID,
        workspace_id: UUID,
        reply_to_message_id: UUID,
        sequence_number: int,
    ) -> ConversationMessage:
        message = ConversationMessage(
            conversation_id=conversation_id,
            workspace_id=workspace_id,
            reply_to_message_id=reply_to_message_id,
            role=MessageRole.ASSISTANT,
            status=MessageStatus.PROCESSING,
            content="",
            sequence_number=sequence_number,
        )
        self._session.add(message)
        await self._session.flush()
        return message

    async def complete_assistant_message(
        self,
        message: ConversationMessage,
        *,
        content: str,
        standalone_query: str,
        answer_request_id: UUID,
        model_name: str,
        prompt_version: str,
        token_count: int,
        history_message_ids: list[UUID],
        document_ids: list[UUID],
        context_classification: str,
        resolution_method: str,
        resolution_confidence: str,
        resolution_metadata: dict[str, object],
    ) -> None:
        message.status = MessageStatus.COMPLETED
        message.content = content
        message.standalone_query = standalone_query
        message.answer_request_id = answer_request_id
        message.model_name = model_name
        message.prompt_version = prompt_version
        message.token_count = token_count
        message.history_message_ids_json = [str(item) for item in history_message_ids]
        message.document_filter_json = [str(item) for item in document_ids]
        message.context_classification = context_classification
        message.resolution_method = resolution_method
        message.resolution_confidence = resolution_confidence
        message.resolution_metadata_json = resolution_metadata
        await self._session.flush()

    async def fail_assistant_message(self, message: ConversationMessage, error_code: str) -> None:
        message.status = MessageStatus.FAILED
        message.error_code = error_code
        message.content = ""
        await self._session.flush()

    async def get_by_id(self, message_id: UUID) -> ConversationMessage | None:
        return await self._session.get(ConversationMessage, message_id)

    async def find_user_by_idempotency(
        self, conversation_id: UUID, idempotency_key: str
    ) -> ConversationMessage | None:
        result = await self._session.execute(
            select(ConversationMessage).where(
                ConversationMessage.conversation_id == conversation_id,
                ConversationMessage.idempotency_key == idempotency_key,
                ConversationMessage.role == MessageRole.USER,
            )
        )
        return result.scalar_one_or_none()

    async def find_reply(self, user_message_id: UUID) -> ConversationMessage | None:
        result = await self._session.execute(
            select(ConversationMessage).where(
                ConversationMessage.reply_to_message_id == user_message_id,
                ConversationMessage.role == MessageRole.ASSISTANT,
            )
        )
        return result.scalar_one_or_none()

    async def has_processing_assistant(self, conversation_id: UUID) -> bool:
        return bool(
            await self._session.scalar(
                select(func.count())
                .select_from(ConversationMessage)
                .where(
                    ConversationMessage.conversation_id == conversation_id,
                    ConversationMessage.role == MessageRole.ASSISTANT,
                    ConversationMessage.status == MessageStatus.PROCESSING,
                )
            )
        )

    async def list_by_conversation(
        self,
        conversation_id: UUID,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[ConversationMessage], int]:
        result = await self._session.execute(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation_id)
            .order_by(ConversationMessage.sequence_number)
            .limit(limit)
            .offset(offset)
        )
        total = await self._session.scalar(
            select(func.count())
            .select_from(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation_id)
        )
        return list(result.scalars()), total or 0

    async def get_recent_messages(
        self, conversation_id: UUID, *, limit: int
    ) -> list[ConversationMessage]:
        result = await self._session.execute(
            select(ConversationMessage)
            .where(
                ConversationMessage.conversation_id == conversation_id,
                ConversationMessage.status == MessageStatus.COMPLETED,
            )
            .order_by(ConversationMessage.sequence_number.desc())
            .limit(limit)
        )
        return list(reversed(list(result.scalars())))
