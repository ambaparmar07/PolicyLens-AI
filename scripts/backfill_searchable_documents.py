import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "apps" / "api"))

from sqlalchemy import select
from app.db.session import async_session_factory, dispose_database_engine
from app.models.document import Document, DocumentStatus


async def main() -> int:
    parser = argparse.ArgumentParser(description="Backfill historical READY documents to SEARCHABLE status.")
    parser.add_argument("--dry-run", action="store_true", help="Report READY documents without updating status.")
    args = parser.parse_args()

    updated = 0
    async with async_session_factory() as session:
        result = await session.execute(
            select(Document).where(Document.status == DocumentStatus.READY)
        )
        ready_docs = list(result.scalars())

        for doc in ready_docs:
            if not args.dry_run:
                doc.status = DocumentStatus.SEARCHABLE
            updated += 1

        if not args.dry_run:
            await session.commit()

    print(
        f"[SEARCHABLE BACKFILL SUMMARY]\n"
        f"  Documents Updated : {updated}\n"
        f"  Dry Run Mode      : {args.dry_run}"
    )

    await dispose_database_engine()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
