import time
from uuid import UUID

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.chunking.tokenizer import RegexTokenCounter
from app.conversations.history import ConversationHistorySelector
from app.conversations.models import SelectedHistory
from app.conversations.resolver import ConversationQueryResolver
from app.conversations.title import create_conversation_title_generator
from app.core.config import Settings
from app.core.exceptions import (
    ApplicationError,
    ConcurrentMessageConflictError,
    ConversationArchivedError,
    ConversationDeletedError,
    ConversationNotFoundError,
    ConversationQuestionTooLongError,
    DebugEndpointDisabledError,
    DuplicateIdempotencyKeyError,
)
from app.models.conversation import (
    Conversation,
    ConversationMessage,
    ConversationStatus,
    MessageStatus,
)
from app.repositories.conversation import ConversationRepository
from app.repositories.conversation_message import ConversationMessageRepository
from app.retrieval.models import RetrievalStrategy
from app.schemas.answer import AnswerCitationResponse, GroundedAnswerResponse
from app.schemas.conversation import (
    ConversationAskRequest,
    ConversationAskResponse,
    ConversationMessageListResponse,
    ConversationMessageResponse,
)
from app.services.conversation import ConversationService
from app.services.grounded_answer import GroundedAnswerService

logger = structlog.get_logger(__name__)


class ConversationalAnswerService:
    def __init__(
        self,
        session: AsyncSession,
        grounded_answers: GroundedAnswerService,
        resolver: ConversationQueryResolver,
        settings: Settings,
    ) -> None:
        self._session = session
        self._grounded = grounded_answers
        self._resolver = resolver
        self._settings = settings
        self._conversations = ConversationRepository(session)
        self._messages = ConversationMessageRepository(session)
        self._conversation_service = ConversationService(session, settings)
        self._history = ConversationHistorySelector(settings)
        self._tokens = RegexTokenCounter()
        self._titles = create_conversation_title_generator(settings)

    async def ask(
        self,
        workspace_id: UUID,
        conversation_id: UUID,
        payload: ConversationAskRequest,
    ) -> ConversationAskResponse:
        if payload.include_debug and not self._settings.enable_debug_endpoints:
            raise DebugEndpointDisabledError
        conversation = await self._conversation_service.get(
            workspace_id, conversation_id, include_deleted=True
        )
        self._validate_active(conversation)
        if payload.idempotency_key:
            existing = await self._existing_idempotent_response(
                conversation, payload.idempotency_key
            )
            if existing is not None:
                return existing
        question = payload.question.strip()
        if len(question) > self._settings.conversation_max_question_characters:
            raise ConversationQuestionTooLongError(
                self._settings.conversation_max_question_characters
            )
        user_message, assistant_message = await self._start_turn(
            conversation, question, payload.idempotency_key
        )
        assistant_message_id = assistant_message.id
        try:
            recent = await self._messages.get_recent_messages(
                conversation.id,
                limit=self._settings.conversation_max_history_messages * 2 + 2,
            )
            history = self._history.select(
                [message for message in recent if message.id != user_message.id]
            )
            resolution_started = time.perf_counter()
            if self._settings.conversation_context_resolution_enabled:
                resolution = await self._resolver.resolve(question, history)
            else:
                from app.conversations.models import (
                    ContextClassification,
                    QueryResolutionOutput,
                    ResolutionConfidence,
                )

                resolution = QueryResolutionOutput(
                    requires_context=False,
                    standalone_query=question,
                    referenced_message_ids=[],
                    resolution_method="disabled",
                    confidence_label=ResolutionConfidence.HIGH,
                    context_classification=ContextClassification.STANDALONE,
                )
            resolution_ms = self._elapsed(resolution_started)
            document_ids = resolve_document_filters(
                payload.document_ids, conversation.document_filter_json
            )
            await self._conversation_service.validate_document_filters(workspace_id, document_ids)
            strategy = (
                payload.retrieval_strategy
                if payload.retrieval_strategy is not None
                else RetrievalStrategy(conversation.default_retrieval_strategy)
            )
            rewrite = (
                payload.rewrite_query
                if payload.rewrite_query is not None
                else conversation.query_rewrite_enabled
            )
            answer = await self._grounded.answer(
                workspace_id,
                question=resolution.standalone_query,
                retrieval_strategy=strategy,
                document_ids=document_ids,
                rewrite_query=rewrite,
                result_limit=self._settings.retrieval_final_limit,
                allow_weak_evidence=None,
                include_debug=payload.include_debug,
            )
            conversation, assistant_message = await self._finish_turn(
                conversation,
                assistant_message,
                answer,
                resolution.standalone_query,
                resolution.referenced_message_ids,
                document_ids,
                resolution.context_classification.value,
                resolution.resolution_method,
                resolution.confidence_label.value,
                {
                    "history_token_count": history.token_count,
                    "history_truncated": history.truncated,
                    "excluded_history_message_ids": [
                        str(item) for item in history.excluded_message_ids
                    ],
                    "context_resolution_latency_ms": resolution_ms,
                    "query_prompt_version": (self._settings.conversation_query_prompt_version),
                },
                question,
            )
            await self._session.refresh(user_message)
            return self._build_response(
                conversation,
                user_message,
                assistant_message,
                answer,
                question,
                resolution.standalone_query,
                resolution.requires_context,
                resolution.resolution_method,
                resolution.referenced_message_ids,
                document_ids,
                history,
                payload.include_debug,
                resolution_ms,
            )
        except Exception as exception:
            await self._session.rollback()
            try:
                current = await self._messages.get_by_id(assistant_message_id)
                if current is not None and current.status is MessageStatus.PROCESSING:
                    error_code = (
                        exception.code
                        if isinstance(exception, ApplicationError)
                        else "conversation_answer_failed"
                    )
                    await self._messages.fail_assistant_message(current, error_code)
                    await self._session.commit()
            except Exception:
                await self._session.rollback()
                logger.exception(
                    "conversation_failure_state_write_failed",
                    conversation_id=str(conversation_id),
                )
            raise

    async def _start_turn(
        self,
        conversation: Conversation,
        question: str,
        idempotency_key: str | None,
    ) -> tuple[ConversationMessage, ConversationMessage]:
        try:
            locked = await self._conversations.get_for_update(conversation.id)
            if locked is None:
                raise ConversationNotFoundError
            self._validate_active(locked)
            if (
                not self._settings.conversation_allow_parallel_messages
                and await self._messages.has_processing_assistant(conversation.id)
            ):
                raise ConcurrentMessageConflictError
            sequence = await self._messages.get_next_sequence_number(conversation.id)
            user = await self._messages.create_user_message(
                conversation_id=conversation.id,
                workspace_id=conversation.workspace_id,
                content=question,
                sequence_number=sequence,
                token_count=self._tokens.count(question),
                idempotency_key=idempotency_key,
            )
            assistant = await self._messages.create_processing_assistant_message(
                conversation_id=conversation.id,
                workspace_id=conversation.workspace_id,
                reply_to_message_id=user.id,
                sequence_number=sequence + 1,
            )
            await self._conversations.update_last_message_at(locked)
            await self._session.commit()
            return user, assistant
        except IntegrityError as exception:
            await self._session.rollback()
            if idempotency_key:
                raise DuplicateIdempotencyKeyError from exception
            raise ConcurrentMessageConflictError from exception

    async def _finish_turn(
        self,
        conversation: Conversation,
        assistant: ConversationMessage,
        answer: GroundedAnswerResponse,
        standalone_query: str,
        history_ids: list[UUID],
        document_ids: list[UUID],
        context_classification: str,
        resolution_method: str,
        confidence: str,
        metadata: dict[str, object],
        original_question: str,
    ) -> tuple[Conversation, ConversationMessage]:
        current = await self._messages.get_by_id(assistant.id)
        current_conversation = await self._conversations.get_by_id(
            conversation.id, include_deleted=True
        )
        if current is None or current_conversation is None:
            raise ConversationNotFoundError
        await self._messages.complete_assistant_message(
            current,
            content=answer.answer,
            standalone_query=standalone_query,
            answer_request_id=answer.id,
            model_name=answer.model,
            prompt_version=answer.prompt_version,
            token_count=self._tokens.count(answer.answer),
            history_message_ids=history_ids,
            document_ids=document_ids,
            context_classification=context_classification,
            resolution_method=resolution_method,
            resolution_confidence=confidence,
            resolution_metadata=metadata,
        )
        if (
            self._settings.conversation_title_generation_enabled
            and current_conversation.title == "New conversation"
        ):
            current_conversation.title = await self._titles.generate(original_question)
        await self._conversations.update_last_message_at(current_conversation)
        await self._session.commit()
        await self._session.refresh(current_conversation)
        await self._session.refresh(current)
        return current_conversation, current

    async def _existing_idempotent_response(
        self, conversation: Conversation, idempotency_key: str
    ) -> ConversationAskResponse | None:
        user = await self._messages.find_user_by_idempotency(conversation.id, idempotency_key)
        if user is None:
            return None
        assistant = await self._messages.find_reply(user.id)
        if (
            assistant is None
            or assistant.status is not MessageStatus.COMPLETED
            or assistant.answer_request_id is None
        ):
            raise DuplicateIdempotencyKeyError
        answer = await self._grounded.get_history(
            conversation.workspace_id, assistant.answer_request_id
        )
        return self._build_response(
            conversation,
            user,
            assistant,
            answer,
            user.content,
            assistant.standalone_query or user.content,
            bool(assistant.history_message_ids_json),
            assistant.resolution_method or "stored",
            [UUID(item) for item in assistant.history_message_ids_json],
            [UUID(item) for item in assistant.document_filter_json],
            None,
            False,
            0,
        )

    async def list_messages(
        self,
        workspace_id: UUID,
        conversation_id: UUID,
        *,
        limit: int,
        offset: int,
    ) -> ConversationMessageListResponse:
        await self._conversation_service.get(workspace_id, conversation_id)
        items, total = await self._messages.list_by_conversation(
            conversation_id, limit=limit, offset=offset
        )
        responses = []
        for message in items:
            citations = []
            if message.answer_request_id is not None:
                answer = await self._grounded.get_history(workspace_id, message.answer_request_id)
                citations = answer.citations
            responses.append(
                self._message_response(
                    message,
                    citations,
                    answer_status=answer.status if message.answer_request_id else None,
                    evidence_status=(answer.evidence_status if message.answer_request_id else None),
                )
            )
        return ConversationMessageListResponse(
            items=responses, total=total, limit=limit, offset=offset
        )

    def _build_response(
        self,
        conversation: Conversation,
        user: ConversationMessage,
        assistant: ConversationMessage,
        answer: GroundedAnswerResponse,
        original_question: str,
        standalone_query: str,
        context_used: bool,
        method: str,
        referenced_ids: list[UUID],
        document_ids: list[UUID],
        history: SelectedHistory | None,
        include_debug: bool,
        resolution_ms: float,
    ) -> ConversationAskResponse:
        debug = None
        if include_debug:
            debug = {
                "context_classification": assistant.context_classification,
                "selected_history_message_ids": [str(item) for item in referenced_ids],
                "excluded_history_message_ids": (
                    [str(item) for item in history.excluded_message_ids]
                    if history is not None
                    else []
                ),
                "history_token_count": (history.token_count if history is not None else 0),
                "history_truncated": (history.truncated if history is not None else False),
                "applied_document_filters": [str(item) for item in document_ids],
                "conversation_query_prompt_version": (
                    self._settings.conversation_query_prompt_version
                ),
                "context_resolution_latency_ms": resolution_ms,
                "answer_debug": answer.debug,
            }
        return ConversationAskResponse(
            conversation=ConversationService.to_response(conversation),
            user_message=self._message_response(user, []),
            assistant_message=self._message_response(
                assistant,
                answer.citations,
                answer_status=answer.status,
                evidence_status=answer.evidence_status,
            ),
            original_question=original_question,
            standalone_query=standalone_query,
            context_used=context_used,
            answer_status=answer.status,
            answer=answer.answer,
            claims=answer.claims,
            citations=answer.citations,
            evidence_status=answer.evidence_status,
            retrieval_strategy=answer.retrieval_strategy,
            query_rewritten=answer.query_rewritten,
            context_resolution_method=method,
            referenced_message_ids=referenced_ids,
            latency=answer.latency,
            debug=debug,
        )

    @staticmethod
    def _message_response(
        message: ConversationMessage,
        citations: list[AnswerCitationResponse],
        *,
        answer_status: str | None = None,
        evidence_status: str | None = None,
    ) -> ConversationMessageResponse:
        return ConversationMessageResponse(
            id=message.id,
            conversation_id=message.conversation_id,
            role=message.role,
            status=message.status,
            content=message.content,
            standalone_query=message.standalone_query,
            answer_request_id=message.answer_request_id,
            sequence_number=message.sequence_number,
            model_name=message.model_name,
            prompt_version=message.prompt_version,
            error_code=message.error_code,
            answer_status=answer_status,
            evidence_status=evidence_status,
            citations=citations,
            created_at=message.created_at,
            updated_at=message.updated_at,
        )

    @staticmethod
    def _validate_active(conversation: Conversation) -> None:
        if conversation.status is ConversationStatus.DELETED:
            raise ConversationDeletedError
        if conversation.status is ConversationStatus.ARCHIVED:
            raise ConversationArchivedError

    async def close(self) -> None:
        await self._grounded.close()

    @staticmethod
    def _elapsed(started: float) -> float:
        return round((time.perf_counter() - started) * 1000, 2)


def resolve_document_filters(
    request_document_ids: list[UUID] | None,
    conversation_document_ids: list[str],
) -> list[UUID]:
    if request_document_ids is not None:
        return request_document_ids
    return [UUID(value) for value in conversation_document_ids]
