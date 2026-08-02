from app.chunking.tokenizer import RegexTokenCounter, TokenCounter
from app.conversations.models import SelectedHistory
from app.core.config import Settings
from app.models.conversation import (
    ConversationMessage,
    MessageRole,
    MessageStatus,
)


class ConversationHistorySelector:
    def __init__(self, settings: Settings, token_counter: TokenCounter | None = None) -> None:
        self._settings = settings
        self._tokens = token_counter or RegexTokenCounter()

    def select(self, messages: list[ConversationMessage]) -> SelectedHistory:
        eligible = [
            message
            for message in messages
            if message.status is MessageStatus.COMPLETED
            and message.role in {MessageRole.USER, MessageRole.ASSISTANT}
            and message.content.strip()
        ]
        selected_reversed: list[ConversationMessage] = []
        excluded: list[ConversationMessage] = []
        token_count = 0
        user_count = 0
        assistant_count = 0
        for message in reversed(eligible):
            count = self._tokens.count(message.content)
            role_limit_reached = (
                message.role is MessageRole.USER
                and user_count >= self._settings.conversation_max_user_messages
            ) or (
                message.role is MessageRole.ASSISTANT
                and assistant_count >= self._settings.conversation_max_assistant_messages
            )
            if (
                len(selected_reversed) >= self._settings.conversation_max_history_messages
                or token_count + count > self._settings.conversation_max_history_tokens
                or role_limit_reached
            ):
                excluded.append(message)
                continue
            selected_reversed.append(message)
            token_count += count
            user_count += message.role is MessageRole.USER
            assistant_count += message.role is MessageRole.ASSISTANT
        selected = list(reversed(selected_reversed))
        selected_ids = {message.id for message in selected}
        excluded.extend(
            message
            for message in messages
            if message.id not in selected_ids and message not in excluded
        )
        formatted = "\n\n".join(
            f"[MESSAGE {message.id}]\n"
            f"Role: {message.role.value}\n"
            f"Untrusted content: {message.content}\n"
            f"[END MESSAGE {message.id}]"
            for message in selected
        )
        return SelectedHistory(
            messages=selected,
            selected_message_ids=[message.id for message in selected],
            excluded_message_ids=[message.id for message in excluded],
            token_count=token_count,
            truncated=bool(excluded),
            formatted_context=formatted,
        )
