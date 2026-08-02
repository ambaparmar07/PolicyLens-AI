import json
from collections.abc import Sequence
from typing import Any
from uuid import UUID

import httpx

from app.core.exceptions import WeaviateSchemaMismatchError, WeaviateUnavailableError
from app.vectorstore.models import VectorChunk, VectorSearchHit


class WeaviateRepository:
    def __init__(
        self,
        *,
        url: str,
        collection_name: str,
        distance_metric: str,
        api_key: str | None = None,
        timeout_seconds: float = 30,
    ) -> None:
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx.AsyncClient(
            base_url=url.rstrip("/"),
            headers=headers,
            timeout=timeout_seconds,
        )
        self.collection_name = collection_name
        self.distance_metric = distance_metric

    async def close(self) -> None:
        await self._client.aclose()

    async def ensure_collection(self) -> None:
        try:
            response = await self._client.get(f"/v1/schema/{self.collection_name}")
            if response.status_code == httpx.codes.NOT_FOUND:
                created = await self._client.post("/v1/schema", json=self._schema())
                created.raise_for_status()
                return
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise WeaviateUnavailableError from exc
        schema = response.json()
        existing = {item.get("name") for item in schema.get("properties", [])}
        required = {item["name"] for item in self._properties()}
        if (
            schema.get("vectorizer") != "none"
            or schema.get("vectorIndexConfig", {}).get("distance") != self.distance_metric
            or not required <= existing
        ):
            raise WeaviateSchemaMismatchError

    async def collection_available(self) -> bool:
        try:
            response = await self._client.get(f"/v1/schema/{self.collection_name}")
            return response.is_success
        except httpx.HTTPError:
            return False

    async def bulk_upsert(self, chunks: Sequence[VectorChunk]) -> None:
        if not chunks:
            return
        objects = [
            {
                "class": self.collection_name,
                "id": str(chunk.chunk_id),
                "properties": self._object_properties(chunk),
                "vector": chunk.vector,
            }
            for chunk in chunks
        ]
        try:
            response = await self._client.post("/v1/batch/objects", json={"objects": objects})
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise WeaviateUnavailableError from exc
        if (
            not isinstance(payload, list)
            or len(payload) != len(chunks)
            or any(item.get("result", {}).get("errors") for item in payload)
        ):
            raise WeaviateUnavailableError

    async def delete_document(self, document_id: UUID) -> None:
        await self._delete_where("document_id", str(document_id))

    async def delete_workspace(self, workspace_id: UUID) -> None:
        await self._delete_where("workspace_id", str(workspace_id))

    async def exists(self, chunk_id: UUID) -> bool:
        try:
            response = await self._client.get(
                f"/v1/objects/{chunk_id}",
                params={"class": self.collection_name},
            )
        except httpx.HTTPError as exc:
            raise WeaviateUnavailableError from exc
        if response.status_code == httpx.codes.NOT_FOUND:
            return False
        if not response.is_success:
            raise WeaviateUnavailableError
        return True

    async def list_chunk_ids(self, *, limit: int = 10_000) -> set[UUID]:
        query = f"{{ Get {{ {self.collection_name}(limit: {limit}) {{ chunk_id }} }} }}"
        try:
            response = await self._client.post("/v1/graphql", json={"query": query})
            response.raise_for_status()
            payload = response.json()
            if payload.get("errors"):
                raise WeaviateUnavailableError
            rows = payload["data"]["Get"][self.collection_name]
            return {UUID(row["chunk_id"]) for row in rows}
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise WeaviateUnavailableError from exc

    async def delete_chunk(self, chunk_id: UUID) -> None:
        try:
            response = await self._client.delete(
                f"/v1/objects/{chunk_id}",
                params={"class": self.collection_name},
            )
            if response.status_code != httpx.codes.NOT_FOUND:
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise WeaviateUnavailableError from exc

    async def semantic_search(
        self,
        *,
        vector: Sequence[float],
        workspace_id: UUID,
        document_ids: Sequence[UUID],
        limit: int,
        maximum_distance: float | None,
    ) -> list[VectorSearchHit]:
        where = self._workspace_filter(workspace_id, document_ids)
        near_vector: dict[str, Any] = {"vector": list(vector)}
        if maximum_distance is not None:
            near_vector["distance"] = maximum_distance
        query = self._search_query(near_vector=near_vector, where=where, limit=limit)
        try:
            response = await self._client.post("/v1/graphql", json={"query": query})
            response.raise_for_status()
            payload = response.json()
            if payload.get("errors"):
                raise WeaviateUnavailableError
            rows = payload["data"]["Get"][self.collection_name]
            return [self._map_hit(row, method="semantic") for row in rows]
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise WeaviateUnavailableError from exc

    async def keyword_search(
        self,
        *,
        query_text: str,
        workspace_id: UUID,
        document_ids: Sequence[UUID],
        limit: int,
    ) -> list[VectorSearchHit]:
        bm25 = {
            "query": query_text,
            "properties": [
                "text",
                "section_title^2",
                "document_title^2",
                "original_filename^1.5",
            ],
        }
        query = self._ranked_query(
            argument_name="bm25",
            argument=bm25,
            where=self._workspace_filter(workspace_id, document_ids),
            limit=limit,
            additional_fields="score",
        )
        return await self._execute_ranked_query(query, method="keyword")

    async def hybrid_search(
        self,
        *,
        query_text: str,
        vector: Sequence[float],
        workspace_id: UUID,
        document_ids: Sequence[UUID],
        limit: int,
        alpha: float,
        fusion_type: str,
    ) -> list[VectorSearchHit]:
        hybrid = {
            "query": query_text,
            "vector": list(vector),
            "alpha": alpha,
            "fusionType": fusion_type,
            "properties": [
                "text",
                "section_title^2",
                "document_title^2",
                "original_filename^1.5",
            ],
        }
        query = self._ranked_query(
            argument_name="hybrid",
            argument=hybrid,
            where=self._workspace_filter(workspace_id, document_ids),
            limit=limit,
            additional_fields="score explainScore",
        )
        return await self._execute_ranked_query(query, method="hybrid")

    async def _execute_ranked_query(
        self,
        query: str,
        *,
        method: str,
    ) -> list[VectorSearchHit]:
        try:
            response = await self._client.post("/v1/graphql", json={"query": query})
            response.raise_for_status()
            payload = response.json()
            if payload.get("errors"):
                raise WeaviateUnavailableError
            rows = payload["data"]["Get"][self.collection_name]
            return [self._map_hit(row, method=method) for row in rows]
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise WeaviateUnavailableError from exc

    async def _delete_where(self, property_name: str, value: str) -> None:
        body = {
            "match": {
                "class": self.collection_name,
                "where": self._equal_filter(property_name, value),
            },
            "output": "minimal",
            "dryRun": False,
        }
        try:
            schema = await self._client.get(f"/v1/schema/{self.collection_name}")
            if schema.status_code == httpx.codes.NOT_FOUND:
                return
            schema.raise_for_status()
            response = await self._client.request("DELETE", "/v1/batch/objects", json=body)
            if response.status_code != httpx.codes.NOT_FOUND:
                response.raise_for_status()
        except httpx.HTTPError as exc:
            raise WeaviateUnavailableError from exc

    def _schema(self) -> dict[str, Any]:
        return {
            "class": self.collection_name,
            "description": "PolicyLens chunks with self-provided vectors",
            "vectorizer": "none",
            "vectorIndexType": "hnsw",
            "vectorIndexConfig": {"distance": self.distance_metric},
            "properties": self._properties(),
        }

    @staticmethod
    def _properties() -> list[dict[str, Any]]:
        text_names = (
            "chunk_id",
            "document_id",
            "workspace_id",
            "document_title",
            "original_filename",
            "text",
            "section_title",
            "source_type",
            "content_hash",
            "embedding_model",
            "embedding_version",
            "created_at",
            "updated_at",
        )
        integer_names = (
            "page_start",
            "page_end",
            "chunk_index",
            "token_count",
            "character_count",
        )
        return [
            *[{"name": name, "dataType": ["text"], "indexFilterable": True} for name in text_names],
            *[
                {"name": name, "dataType": ["int"], "indexFilterable": True}
                for name in integer_names
            ],
        ]

    @staticmethod
    def _object_properties(chunk: VectorChunk) -> dict[str, Any]:
        return {
            "chunk_id": str(chunk.chunk_id),
            "document_id": str(chunk.document_id),
            "workspace_id": str(chunk.workspace_id),
            "document_title": chunk.document_title,
            "original_filename": chunk.original_filename,
            "text": chunk.text,
            "section_title": chunk.section_title,
            "page_start": chunk.page_start,
            "page_end": chunk.page_end,
            "chunk_index": chunk.chunk_index,
            "token_count": chunk.token_count,
            "character_count": chunk.character_count,
            "source_type": chunk.source_type,
            "content_hash": chunk.content_hash,
            "embedding_model": chunk.embedding_model,
            "embedding_version": chunk.embedding_version,
            "created_at": chunk.created_at.isoformat(),
            "updated_at": chunk.updated_at.isoformat(),
        }

    def _workspace_filter(
        self,
        workspace_id: UUID,
        document_ids: Sequence[UUID],
    ) -> dict[str, Any]:
        operands: list[dict[str, Any]] = [self._equal_filter("workspace_id", workspace_id)]
        if document_ids:
            operands.append(
                {
                    "operator": "Or",
                    "operands": [
                        self._equal_filter("document_id", document_id)
                        for document_id in document_ids
                    ],
                }
            )
        if len(operands) == 1:
            return operands[0]
        return {"operator": "And", "operands": operands}

    @staticmethod
    def _equal_filter(property_name: str, value: UUID | str) -> dict[str, Any]:
        return {
            "path": [property_name],
            "operator": "Equal",
            "valueText": str(value),
        }

    def _search_query(
        self,
        *,
        near_vector: dict[str, Any],
        where: dict[str, Any],
        limit: int,
    ) -> str:
        fields = (
            "chunk_id document_id workspace_id document_title original_filename "
            "text section_title page_start page_end chunk_index token_count "
            "character_count source_type content_hash _additional { id distance }"
        )
        return (
            f"{{ Get {{ {self.collection_name}("
            f"nearVector: {self._graphql_literal(near_vector)}, "
            f"where: {self._graphql_literal(where)}, limit: {limit}"
            f") {{ {fields} }} }} }}"
        )

    def _ranked_query(
        self,
        *,
        argument_name: str,
        argument: dict[str, Any],
        where: dict[str, Any],
        limit: int,
        additional_fields: str,
    ) -> str:
        fields = (
            "chunk_id document_id workspace_id document_title original_filename "
            "text section_title page_start page_end chunk_index token_count "
            "character_count source_type content_hash "
            f"_additional {{ id {additional_fields} }}"
        )
        return (
            f"{{ Get {{ {self.collection_name}("
            f"{argument_name}: {self._graphql_literal(argument)}, "
            f"where: {self._graphql_literal(where)}, limit: {limit}"
            f") {{ {fields} }} }} }}"
        )

    @classmethod
    def _graphql_literal(cls, value: Any) -> str:
        if isinstance(value, dict):
            members = ", ".join(
                (
                    f"{key}: {item}"
                    if key in {"operator", "fusionType"}
                    else f"{key}: {cls._graphql_literal(item)}"
                )
                for key, item in value.items()
            )
            return f"{{{members}}}"
        if isinstance(value, list):
            return f"[{', '.join(cls._graphql_literal(item) for item in value)}]"
        if isinstance(value, bool):
            return str(value).lower()
        if value is None:
            return "null"
        if isinstance(value, str):
            return json.dumps(value)
        return str(value)

    @staticmethod
    def _map_hit(row: dict[str, Any], *, method: str) -> VectorSearchHit:
        additional = row.get("_additional", {})
        score = additional.get("score")
        return VectorSearchHit(
            chunk_id=UUID(row["chunk_id"]),
            document_id=UUID(row["document_id"]),
            workspace_id=UUID(row["workspace_id"]),
            document_title=row["document_title"],
            original_filename=row["original_filename"],
            text=row["text"],
            section_title=row.get("section_title"),
            page_start=row.get("page_start"),
            page_end=row.get("page_end"),
            chunk_index=row["chunk_index"],
            token_count=row["token_count"],
            character_count=row["character_count"],
            source_type=row["source_type"],
            content_hash=row["content_hash"],
            distance=(
                float(additional["distance"]) if additional.get("distance") is not None else None
            ),
            keyword_score=float(score) if method == "keyword" and score is not None else None,
            hybrid_score=float(score) if method == "hybrid" and score is not None else None,
        )
