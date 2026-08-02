from app.core.config import Settings
from app.vectorstore.weaviate import WeaviateRepository


def create_weaviate_repository(settings: Settings) -> WeaviateRepository:
    return WeaviateRepository(
        url=str(settings.weaviate_url),
        collection_name=settings.weaviate_collection_name,
        distance_metric=settings.weaviate_distance_metric,
        api_key=settings.weaviate_api_key,
        timeout_seconds=settings.embedding_request_timeout_seconds,
    )
