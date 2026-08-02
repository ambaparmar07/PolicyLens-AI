import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "apps" / "api"))

from app.core.config import get_settings
from app.db.session import async_session_factory, dispose_database_engine
from app.repositories.document_outbox import DocumentOutboxRepository
from app.services.outbox_dispatcher import OutboxDispatcher


async def main() -> int:
    parser = argparse.ArgumentParser(description="Retry pending document outbox events.")
    parser.add_argument("--dry-run", action="store_true", help="Count pending outbox events without publishing.")
    parser.add_argument("--limit", type=int, default=100, help="Maximum events to publish in batch.")
    args = parser.parse_args()

    settings = get_settings()
    async with async_session_factory() as session:
        if args.dry_run:
            outbox_repo = DocumentOutboxRepository(session)
            pending = await outbox_repo.list_pending(limit=args.limit)
            published_count = len(pending)
        else:
            dispatcher = OutboxDispatcher(session, settings)
            published_count = await dispatcher.dispatch_pending(limit=args.limit)

    print(
        f"[OUTBOX RETRY SUMMARY]\n"
        f"  Events Processed : {published_count}\n"
        f"  Dry Run Mode     : {args.dry_run}"
    )

    await dispose_database_engine()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
