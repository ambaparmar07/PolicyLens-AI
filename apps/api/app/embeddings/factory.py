from app.core.config import Settings
from app.core.exceptions import InvalidEmbeddingConfigurationError
from app.embeddings.base import EmbeddingProvider
from app.embeddings.deterministic import DeterministicEmbeddingProvider
from app.embeddings.openai import OpenAICompatibleEmbeddingProvider


def create_embedding_provider(settings: Settings) -> EmbeddingProvider:
    if settings.embedding_provider == "deterministic":
        return DeterministicEmbeddingProvider(
            dimensions=settings.embedding_dimensions,
            model_name=settings.embedding_model,
            batch_size=settings.embedding_batch_size,
        )
    if settings.embedding_provider == "openai":
        if not settings.embedding_api_key:
            raise InvalidEmbeddingConfigurationError("EMBEDDING_API_KEY is required")
        return OpenAICompatibleEmbeddingProvider(
            model_name=settings.embedding_model,
            dimensions=settings.embedding_dimensions,
            batch_size=settings.embedding_batch_size,
            api_key=settings.embedding_api_key,
            base_url=str(settings.embedding_base_url),
            timeout=settings.embedding_request_timeout_seconds,
            max_retries=settings.embedding_max_retries,
        )
    raise InvalidEmbeddingConfigurationError("Unsupported embedding provider")
