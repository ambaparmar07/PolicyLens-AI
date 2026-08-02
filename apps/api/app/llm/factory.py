from app.core.config import Settings
from app.core.exceptions import InvalidLLMConfigurationError
from app.llm.base import LLMProvider
from app.llm.deterministic import DeterministicLLMProvider
from app.llm.openai import OpenAICompatibleLLMProvider


def create_llm_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "deterministic":
        return DeterministicLLMProvider(
            model_name=settings.llm_model,
            maximum_context_tokens=settings.llm_max_context_tokens,
        )
    if settings.llm_provider in {"openai", "openai_compatible"}:
        if not settings.llm_api_key:
            raise InvalidLLMConfigurationError("LLM_API_KEY is required")
        return OpenAICompatibleLLMProvider(
            model_name=settings.llm_model,
            api_key=settings.llm_api_key,
            base_url=str(settings.llm_base_url),
            timeout=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
            temperature=settings.llm_temperature,
            max_output_tokens=settings.llm_max_output_tokens,
            maximum_context_tokens=settings.llm_max_context_tokens,
        )
    raise InvalidLLMConfigurationError("Unsupported LLM provider")
