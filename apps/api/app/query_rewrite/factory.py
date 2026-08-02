from pathlib import Path

from app.core.config import Settings
from app.core.exceptions import InvalidEmbeddingConfigurationError
from app.query_rewrite.base import QueryRewriteProvider
from app.query_rewrite.providers import (
    NoOpQueryRewriter,
    OpenAICompatibleQueryRewriter,
    RuleBasedQueryRewriter,
)

DEFAULT_PROMPT = (
    "Rewrite the input as one concise search query. Preserve exact identifiers, "
    "section numbers, quoted phrases, and acronyms. Do not answer or add facts."
)


def _load_prompt(version: str) -> str:
    path = Path("prompts") / "query_rewrite" / f"{version}.yaml"
    if not path.is_file():
        return DEFAULT_PROMPT
    content = path.read_text(encoding="utf-8")
    marker = "system_prompt: |"
    if marker not in content:
        return DEFAULT_PROMPT
    return content.split(marker, 1)[1].strip()


def create_query_rewriter(settings: Settings) -> QueryRewriteProvider:
    if settings.query_rewrite_provider == "none":
        return NoOpQueryRewriter()
    if settings.query_rewrite_provider == "rule_based":
        return RuleBasedQueryRewriter()
    if settings.query_rewrite_provider == "openai":
        if not settings.query_rewrite_api_key:
            raise InvalidEmbeddingConfigurationError("QUERY_REWRITE_API_KEY is required")
        return OpenAICompatibleQueryRewriter(
            model_name=settings.query_rewrite_model,
            api_key=settings.query_rewrite_api_key,
            base_url=str(settings.query_rewrite_base_url),
            timeout=settings.query_rewrite_timeout_seconds,
            max_retries=settings.query_rewrite_max_retries,
            prompt=_load_prompt(settings.query_rewrite_prompt_version),
        )
    raise InvalidEmbeddingConfigurationError("Unsupported query rewrite provider")
