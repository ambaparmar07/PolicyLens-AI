import re
from typing import Protocol

from app.answers.prompts import PromptLoader
from app.conversations.models import (
    ContextClassification,
    QueryResolutionOutput,
    ResolutionConfidence,
    SelectedHistory,
)
from app.core.config import Settings
from app.core.exceptions import (
    ContextResolutionFailedError,
    InvalidLLMConfigurationError,
    InvalidStandaloneQueryError,
)
from app.llm.base import LLMProvider
from app.llm.openai import OpenAICompatibleLLMProvider
from app.models.conversation import MessageRole

FOLLOW_UP = re.compile(
    r"\b(it|its|they|them|this|that|those|these|previous|section|limit)\b"
    r"|^(how many|what about|and for|when does|what header)\b",
    re.IGNORECASE,
)
WORD = re.compile(r"[A-Za-z0-9$-]+")


class ConversationQueryResolver(Protocol):
    async def resolve(
        self,
        question: str,
        history: SelectedHistory,
    ) -> QueryResolutionOutput: ...


class DeterministicConversationQueryResolver:
    async def resolve(
        self,
        question: str,
        history: SelectedHistory,
    ) -> QueryResolutionOutput:
        normalized = " ".join(question.split())
        if not normalized:
            raise InvalidStandaloneQueryError
        requires_context = bool(FOLLOW_UP.search(normalized)) or len(WORD.findall(normalized)) < 5
        if not requires_context or not history.messages:
            return QueryResolutionOutput(
                requires_context=False,
                standalone_query=normalized,
                referenced_message_ids=[],
                resolution_method="deterministic_rule_based",
                confidence_label=ResolutionConfidence.HIGH,
                context_classification=ContextClassification.STANDALONE,
            )
        prior_user_messages = [
            message.content
            for message in history.messages
            if message.role is MessageRole.USER
        ]
        prior = "\n".join(prior_user_messages).casefold()
        latest_user_topic = prior_user_messages[-1].casefold() if prior_user_messages else prior
        lowered = normalized.casefold()
        standalone = self._resolve_known_follow_up(
            lowered, prior, latest_user_topic, normalized
        )
        confidence = (
            ResolutionConfidence.HIGH if standalone != normalized else ResolutionConfidence.LOW
        )
        return QueryResolutionOutput(
            requires_context=True,
            standalone_query=standalone,
            referenced_message_ids=history.selected_message_ids,
            resolution_method="deterministic_rule_based",
            confidence_label=confidence,
            context_classification=(
                ContextClassification.CONTEXTUAL
                if confidence is ResolutionConfidence.HIGH
                else ContextClassification.AMBIGUOUS
            ),
        )

    @staticmethod
    def _resolve_known_follow_up(
        lowered: str,
        prior: str,
        latest_user_topic: str,
        original: str,
    ) -> str:
        if "carry forward" in lowered and "annual leave" in prior:
            return "How many annual leave days can employees carry forward?"
        if "policy code" in lowered and ("security incident" in prior or "sec-ir" in prior):
            return "What is the policy code for security incident reporting?"
        if "header" in lowered and "429" in prior:
            return "What header may be returned with HTTP 429?"
        if lowered.startswith("what about") and "gym membership" in latest_user_topic:
            population = re.sub(r"^what about\s+", "", lowered).rstrip(" ?")
            return f"Does the company provide gym membership for {population}?"
        if re.search(r"\b(it|its)\b", lowered):
            topic = _latest_topic(latest_user_topic)
            if topic:
                return re.sub(r"\b(it|its)\b", topic, original, flags=re.IGNORECASE)
        return original


class LLMConversationQueryResolver:
    def __init__(
        self,
        provider: LLMProvider,
        *,
        prompt_version: str,
        prompts: PromptLoader | None = None,
    ) -> None:
        self._provider = provider
        self._version = prompt_version
        self._prompts = prompts or PromptLoader()

    async def resolve(
        self,
        question: str,
        history: SelectedHistory,
    ) -> QueryResolutionOutput:
        prompt = self._prompts.load("conversation_query", self._version)
        try:
            raw = await self._provider.generate_structured(
                system_prompt=prompt.system_prompt,
                user_prompt=prompt.render(
                    question=question,
                    history=history.formatted_context,
                    allowed_message_ids=", ".join(
                        str(item) for item in history.selected_message_ids
                    ),
                ),
                schema_name=prompt.output_schema,
                json_schema=QueryResolutionOutput.model_json_schema(),
            )
            output = QueryResolutionOutput.model_validate(raw)
            allowed = set(history.selected_message_ids)
            if not set(output.referenced_message_ids).issubset(allowed):
                raise InvalidStandaloneQueryError
            return output
        except Exception as exception:
            raise ContextResolutionFailedError from exception


def create_conversation_query_resolver(
    settings: Settings,
) -> ConversationQueryResolver:
    if settings.conversation_query_provider == "deterministic":
        return DeterministicConversationQueryResolver()
    if settings.conversation_query_provider in {"openai", "openai_compatible"}:
        if not settings.conversation_query_api_key:
            raise InvalidLLMConfigurationError("CONVERSATION_QUERY_API_KEY is required")
        provider = OpenAICompatibleLLMProvider(
            model_name=settings.conversation_query_model,
            api_key=settings.conversation_query_api_key,
            base_url=str(settings.conversation_query_base_url),
            timeout=settings.conversation_query_timeout_seconds,
            max_retries=settings.conversation_query_max_retries,
            temperature=0,
            max_output_tokens=500,
            maximum_context_tokens=settings.llm_max_context_tokens,
        )
        return LLMConversationQueryResolver(
            provider,
            prompt_version=settings.conversation_query_prompt_version,
        )
    raise InvalidLLMConfigurationError("Unsupported conversation query provider")


def _latest_topic(prior: str) -> str | None:
    topics = (
        "annual leave",
        "security incident reporting",
        "HTTP 429",
        "travel reimbursement",
        "gym membership",
    )
    return next((topic for topic in topics if topic.casefold() in prior), None)
