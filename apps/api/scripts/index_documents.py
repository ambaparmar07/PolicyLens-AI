import argparse
import asyncio
from uuid import UUID

from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import AsyncSessionFactory, dispose_database_engine
from app.embeddings.factory import create_embedding_provider
from app.models.document import Document, DocumentStatus
from app.services.document_indexing import DocumentIndexingService
from app.vectorstore.factory import create_weaviate_repository


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Index ready PolicyLens documents")
    parser.add_argument("--workspace-id", type=UUID)
    parser.add_argument("--document-id", type=UUID)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--continue-on-error", action="store_true")
    return parser.parse_args()


async def run(args: argparse.Namespace) -> int:
    settings = get_settings()
    failures = 0
    async with AsyncSessionFactory() as session:
        statement = select(Document).where(Document.status == DocumentStatus.READY)
        if args.workspace_id:
            statement = statement.where(Document.workspace_id == args.workspace_id)
        if args.document_id:
            statement = statement.where(Document.id == args.document_id)
        if args.limit:
            statement = statement.limit(args.limit)
        documents = list((await session.scalars(statement)).all())
        vectors = create_weaviate_repository(settings)
        service = DocumentIndexingService(
            session,
            create_embedding_provider(settings),
            vectors,
            settings,
        )
        try:
            for document in documents:
                try:
                    result = await service.index(
                        document.workspace_id,
                        document.id,
                        force=args.force,
                    )
                    print(
                        f"{document.id}: indexed={result.indexed_chunks} "
                        f"skipped={result.skipped_chunks}"
                    )
                except Exception as exc:
                    failures += 1
                    print(f"{document.id}: failed ({type(exc).__name__})")
                    if not args.continue_on_error:
                        raise
        finally:
            await service.close()
    await dispose_database_engine()
    return failures


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run(parse_args())))
