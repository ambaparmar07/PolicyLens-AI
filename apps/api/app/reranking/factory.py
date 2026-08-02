from app.core.config import Settings
from app.core.exceptions import InvalidEmbeddingConfigurationError
from app.reranking.base import Reranker
from app.reranking.cohere import CohereCompatibleReranker
from app.reranking.deterministic import DeterministicReranker
from app.reranking.local import LocalCrossEncoderReranker


def create_reranker(settings: Settings) -> Reranker:
    if settings.reranker_provider == "deterministic":
        return DeterministicReranker(settings.reranker_model)
    if settings.reranker_provider == "local":
        return LocalCrossEncoderReranker(settings.reranker_model)
    if settings.reranker_provider == "cohere":
        if not settings.reranker_api_key:
            raise InvalidEmbeddingConfigurationError("RERANKER_API_KEY is required")
        return CohereCompatibleReranker(
            model_name=settings.reranker_model,
            api_key=settings.reranker_api_key,
            base_url=str(settings.reranker_base_url),
            timeout=settings.reranker_timeout_seconds,
            max_retries=settings.reranker_max_retries,
        )
    raise InvalidEmbeddingConfigurationError("Unsupported reranker provider")
