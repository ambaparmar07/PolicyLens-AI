import re
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from app.answers.prompts import PromptLoader
from app.core.config import Settings
from app.core.exceptions import (
    ConversationTitleGenerationFailedError,
    InvalidLLMConfigurationError,
)
from app.llm.base import LLMProvider
from app.llm.openai import OpenAICompatibleLLMProvider

TITLE_UNSAFE = re.compile(r"<[^>]*>|\[(?:C\d+)\]|[\x00-\x1f\x7f]")
TITLE_WORDS = re.compile(r"[A-Za-z0-9$-]+")
QUESTION_FILLER = {
    "a",
    "an",
    "are",
    "can",
    "do",
    "does",
    "how",
    "is",
    "many",
    "much",
    "of",
    "the",
    "to",
    "what",
    "when",
}


class ConversationTitleGenerator(Protocol):
    async def generate(self, question: str) -> str: ...


class ConversationTitleOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1)


def sanitize_conversation_title(value: str, maximum: int) -> str:
    cleaned = TITLE_UNSAFE.sub(" ", value)
    cleaned = " ".join(cleaned.split()).strip(" .,:;!?-")
    return cleaned[:maximum].rstrip()


class DeterministicConversationTitleGenerator:
    def __init__(self, maximum: int) -> None:
        self._maximum = maximum

    async def generate(self, question: str) -> str:
        lowered = question.casefold()
        mappings = (
            ("annual leave", "Annual Leave Allowance"),
            ("security incident", "Security Incident Reporting"),
            ("http 429", "HTTP 429 Handling"),
            ("travel", "Travel Reimbursement"),
            ("gym membership", "Gym Membership"),
        )
        for term, title in mappings:
            if term in lowered:
                return title[: self._maximum]
        words = [
            word for word in TITLE_WORDS.findall(question) if word.casefold() not in QUESTION_FILLER
        ][:7]
        title = " ".join(words).title() or "New conversation"
        return sanitize_conversation_title(title, self._maximum)


class LLMConversationTitleGenerator:
    def __init__(
        self,
        provider: LLMProvider,
        *,
        maximum: int,
        prompt_version: str,
        prompts: PromptLoader | None = None,
    ) -> None:
        self._provider = provider
        self._maximum = maximum
        self._version = prompt_version
        self._prompts = prompts or PromptLoader()

    async def generate(self, question: str) -> str:
        prompt = self._prompts.load("conversation_title", self._version)
        try:
            raw = await self._provider.generate_structured(
                system_prompt=prompt.system_prompt,
                user_prompt=prompt.render(
                    question=question,
                    maximum_characters=self._maximum,
                ),
                schema_name=prompt.output_schema,
                json_schema=ConversationTitleOutput.model_json_schema(),
            )
            title = ConversationTitleOutput.model_validate(raw).title
            sanitized = sanitize_conversation_title(title, self._maximum)
            if not sanitized:
                raise ConversationTitleGenerationFailedError
            return sanitized
        except ConversationTitleGenerationFailedError:
            raise
        except Exception as exception:
            raise ConversationTitleGenerationFailedError from exception


def create_conversation_title_generator(
    settings: Settings,
) -> ConversationTitleGenerator:
    if settings.conversation_title_provider == "deterministic":
        return DeterministicConversationTitleGenerator(settings.conversation_max_title_characters)
    if settings.conversation_title_provider in {"openai", "openai_compatible"}:
        api_key = settings.conversation_query_api_key or settings.llm_api_key
        if not api_key:
            raise InvalidLLMConfigurationError(
                "CONVERSATION_QUERY_API_KEY or LLM_API_KEY is required "
                "for conversation title generation"
            )
        provider = OpenAICompatibleLLMProvider(
            model_name=settings.conversation_title_model,
            api_key=api_key,
            base_url=str(settings.conversation_query_base_url),
            timeout=settings.conversation_query_timeout_seconds,
            max_retries=settings.conversation_query_max_retries,
            temperature=0,
            max_output_tokens=100,
            maximum_context_tokens=settings.llm_max_context_tokens,
        )
        return LLMConversationTitleGenerator(
            provider,
            maximum=settings.conversation_max_title_characters,
            prompt_version=settings.conversation_title_prompt_version,
        )
    raise InvalidLLMConfigurationError("Unsupported conversation title provider")
