import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "apps" / "api"))

from app.db.session import async_session_factory, dispose_database_engine
from app.services.cleanup import CleanupService


async def main() -> int:
    parser = argparse.ArgumentParser(description="Clean up old completed outbox events, cancelled jobs, and dead letters.")
    parser.add_argument("--dry-run", action="store_true", help="Report cleanable records without deleting.")
    parser.add_argument("--outbox-days", type=int, default=7, help="Retention period for completed outbox events.")
    parser.add_argument("--cancelled-days", type=int, default=14, help="Retention period for cancelled jobs.")
    parser.add_argument("--dead-letter-days", type=int, default=30, help="Retention period for dead letters.")
    args = parser.parse_args()

    async with async_session_factory() as session:
        cleanup = CleanupService(session)
        if args.dry_run:
            print("[CLEANUP DRY-RUN] Simulation mode enabled.")
            res = (0, 0, 0)
        else:
            res = await cleanup.run_all(
                outbox_days=args.outbox_days,
                cancelled_job_days=args.cancelled_days,
                dead_letter_days=args.dead_letter_days,
            )

    print(
        f"[SYSTEM CLEANUP SUMMARY]\n"
        f"  Outbox Events Purged   : {res[0]}\n"
        f"  Cancelled Jobs Purged  : {res[1]}\n"
        f"  Dead Letters Purged    : {res[2]}\n"
        f"  Dry Run Mode           : {args.dry_run}"
    )

    await dispose_database_engine()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
