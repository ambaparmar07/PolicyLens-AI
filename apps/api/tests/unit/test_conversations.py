from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from app.conversations.history import ConversationHistorySelector
from app.conversations.models import ContextClassification
from app.conversations.resolver import DeterministicConversationQueryResolver
from app.conversations.title import (
    DeterministicConversationTitleGenerator,
    sanitize_conversation_title,
)
from app.core.config import Settings
from app.core.exceptions import InvalidConversationStatusTransitionError
from app.models.conversation import (
    ConversationMessage,
    ConversationStatus,
    MessageRole,
    MessageStatus,
)
from app.services.conversation_status import validate_conversation_status_transition
from app.services.conversational_answer import resolve_document_filters


def settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "DATABASE_URL": "postgresql://policylens:test@localhost/policylens",
        "WEAVIATE_URL": "http://localhost:8080",
    }
    values.update(overrides)
    return Settings(**values)


def message(
    role: MessageRole,
    content: str,
    sequence: int,
    *,
    status: MessageStatus = MessageStatus.COMPLETED,
) -> ConversationMessage:
    now = datetime.now(UTC)
    return ConversationMessage(
        id=uuid4(),
        conversation_id=uuid4(),
        workspace_id=uuid4(),
        role=role,
        status=status,
        content=content,
        sequence_number=sequence,
        created_at=now,
        updated_at=now,
    )


@pytest.mark.asyncio
async def test_standalone_question_does_not_use_history() -> None:
    history = ConversationHistorySelector(settings()).select(
        [message(MessageRole.USER, "Tell me about annual leave.", 0)]
    )
    result = await DeterministicConversationQueryResolver().resolve(
        "When must security incidents be reported?", history
    )
    assert result.context_classification is ContextClassification.STANDALONE
    assert result.referenced_message_ids == []


@pytest.mark.asyncio
async def test_pronoun_follow_up_becomes_standalone_query() -> None:
    messages = [
        message(
            MessageRole.USER,
            "How many annual leave days do employees receive?",
            0,
        ),
        message(
            MessageRole.ASSISTANT,
            "Employees receive 20 days of annual leave. [C1]",
            1,
        ),
    ]
    history = ConversationHistorySelector(settings()).select(messages)
    result = await DeterministicConversationQueryResolver().resolve(
        "How many can they carry forward?", history
    )
    assert result.requires_context
    assert result.standalone_query == ("How many annual leave days can employees carry forward?")
    assert result.referenced_message_ids == [item.id for item in messages]


@pytest.mark.asyncio
async def test_exact_identifier_is_preserved_in_follow_up() -> None:
    history = ConversationHistorySelector(settings()).select(
        [message(MessageRole.USER, "What does HTTP 429 mean?", 0)]
    )
    result = await DeterministicConversationQueryResolver().resolve(
        "What header may be returned with it?", history
    )
    assert result.standalone_query == "What header may be returned with HTTP 429?"


@pytest.mark.asyncio
async def test_security_policy_code_follow_up() -> None:
    history = ConversationHistorySelector(settings()).select(
        [
            message(
                MessageRole.USER,
                "When must security incidents be reported?",
                0,
            )
        ]
    )
    result = await DeterministicConversationQueryResolver().resolve(
        "What is its policy code?", history
    )
    assert result.standalone_query == ("What is the policy code for security incident reporting?")


@pytest.mark.asyncio
async def test_unsupported_follow_up_preserves_previous_user_topic() -> None:
    messages = [
        message(MessageRole.USER, "Does the company provide gym membership?", 0),
        message(
            MessageRole.ASSISTANT,
            "I could not find enough evidence in the provided documents.",
            1,
        ),
    ]
    history = ConversationHistorySelector(settings()).select(messages)
    result = await DeterministicConversationQueryResolver().resolve(
        "What about part-time employees?", history
    )
    assert result.standalone_query == (
        "Does the company provide gym membership for part-time employees?"
    )


def test_history_excludes_failed_and_processing_messages() -> None:
    completed = message(MessageRole.USER, "Annual leave policy", 0)
    failed = message(
        MessageRole.ASSISTANT,
        "Unsafe draft",
        1,
        status=MessageStatus.FAILED,
    )
    processing = message(
        MessageRole.ASSISTANT,
        "Partial answer",
        2,
        status=MessageStatus.PROCESSING,
    )
    result = ConversationHistorySelector(settings()).select([completed, failed, processing])
    assert result.selected_message_ids == [completed.id]
    assert failed.id in result.excluded_message_ids
    assert processing.id in result.excluded_message_ids


def test_history_respects_token_and_message_budgets() -> None:
    messages = [
        message(MessageRole.USER, f"message {index} " + "word " * 20, index) for index in range(5)
    ]
    result = ConversationHistorySelector(
        settings(
            conversation_max_history_messages=2,
            conversation_max_history_tokens=50,
            conversation_max_user_messages=2,
        )
    ).select(messages)
    assert len(result.messages) == 2
    assert result.truncated
    assert result.messages[-1].id == messages[-1].id


@pytest.mark.parametrize(
    ("current", "requested"),
    [
        (ConversationStatus.ACTIVE, ConversationStatus.ARCHIVED),
        (ConversationStatus.ARCHIVED, ConversationStatus.ACTIVE),
        (ConversationStatus.ACTIVE, ConversationStatus.DELETED),
    ],
)
def test_valid_conversation_status_transitions(
    current: ConversationStatus, requested: ConversationStatus
) -> None:
    validate_conversation_status_transition(current, requested)


def test_deleted_conversation_is_terminal() -> None:
    with pytest.raises(InvalidConversationStatusTransitionError):
        validate_conversation_status_transition(
            ConversationStatus.DELETED, ConversationStatus.ACTIVE
        )


def test_title_sanitization_removes_html_controls_and_citations() -> None:
    assert (
        sanitize_conversation_title("<script>alert(1)</script> Leave [C1]\x00", 40)
        == "alert(1) Leave"
    )


@pytest.mark.asyncio
async def test_deterministic_title_generation() -> None:
    title = await DeterministicConversationTitleGenerator(120).generate(
        "How many annual leave days do employees receive?"
    )
    assert title == "Annual Leave Allowance"


def test_document_filter_precedence() -> None:
    conversation_id = uuid4()
    request_id = uuid4()
    assert resolve_document_filters([request_id], [str(conversation_id)]) == [request_id]
    assert resolve_document_filters(None, [str(conversation_id)]) == [conversation_id]
    assert resolve_document_filters([], [str(conversation_id)]) == []


def test_message_sequence_snapshot_fields_are_plain_metadata() -> None:
    identifiers = [uuid4(), uuid4()]
    item = message(MessageRole.ASSISTANT, "Validated answer [C1]", 3)
    item.history_message_ids_json = [str(value) for value in identifiers]
    assert item.sequence_number == 3
    assert [UUID(value) for value in item.history_message_ids_json] == identifiers
