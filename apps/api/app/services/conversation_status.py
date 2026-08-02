from app.core.exceptions import InvalidConversationStatusTransitionError
from app.models.conversation import ConversationStatus

ALLOWED_CONVERSATION_TRANSITIONS = {
    ConversationStatus.ACTIVE: {
        ConversationStatus.ARCHIVED,
        ConversationStatus.DELETED,
    },
    ConversationStatus.ARCHIVED: {
        ConversationStatus.ACTIVE,
        ConversationStatus.DELETED,
    },
    ConversationStatus.DELETED: set(),
}


def validate_conversation_status_transition(
    current: ConversationStatus, requested: ConversationStatus
) -> None:
    if current == requested:
        return
    if requested not in ALLOWED_CONVERSATION_TRANSITIONS[current]:
        raise InvalidConversationStatusTransitionError(current.value, requested.value)
