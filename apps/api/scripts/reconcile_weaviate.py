import argparse
import asyncio
from uuid import UUID

from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import AsyncSessionFactory, dispose_database_engine
from app.embeddings.factory import create_embedding_provider
from app.embeddings.input import embedding_input_hash
from app.models.document import Document
from app.models.document_chunk import ChunkIndexStatus, DocumentChunk
from app.services.document_indexing import DocumentIndexingService
from app.vectorstore.factory import create_weaviate_repository


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Reconcile PostgreSQL and Weaviate")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--fix", action="store_true")
    parser.add_argument("--workspace-id", type=UUID)
    parser.add_argument("--document-id", type=UUID)
    args = parser.parse_args()
    if args.dry_run and args.fix:
        parser.error("--dry-run and --fix are mutually exclusive")
    return args


async def run(args: argparse.Namespace) -> int:
    settings = get_settings()
    async with AsyncSessionFactory() as session:
        statement = select(DocumentChunk)
        if args.workspace_id:
            statement = statement.where(DocumentChunk.workspace_id == args.workspace_id)
        if args.document_id:
            statement = statement.where(DocumentChunk.document_id == args.document_id)
        chunks = list((await session.scalars(statement)).all())
        vectors = create_weaviate_repository(settings)
        provider = create_embedding_provider(settings)
        await vectors.ensure_collection()
        vector_ids = await vectors.list_chunk_ids()
        database_ids = {chunk.id for chunk in chunks}
        missing = database_ids - vector_ids
        orphans = (
            vector_ids - database_ids if not (args.workspace_id or args.document_id) else set()
        )
        stale = {
            chunk.id
            for chunk in chunks
            if chunk.index_status is ChunkIndexStatus.FAILED
            or chunk.embedding_input_hash
            != embedding_input_hash(
                chunk,
                model_name=provider.model_name,
                dimensions=provider.dimensions,
                template_version=settings.embedding_input_template_version,
            )
        }
        print(f"missing={len(missing)} stale={len(stale)} orphaned={len(orphans)}")
        if args.fix:
            document_ids = {chunk.document_id for chunk in chunks if chunk.id in missing | stale}
            service = DocumentIndexingService(session, provider, vectors, settings)
            documents = {
                document.id: document
                for document in (
                    await session.scalars(select(Document).where(Document.id.in_(document_ids)))
                ).all()
            }
            for document in documents.values():
                await service.index(document.workspace_id, document.id, force=True)
            for chunk_id in orphans:
                await vectors.delete_chunk(chunk_id)
        await vectors.close()
    await dispose_database_engine()
    return len(missing | stale | orphans)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run(parse_args())))
