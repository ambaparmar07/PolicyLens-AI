import argparse
import asyncio
import sys
from pathlib import Path

# Add apps/api to python path
sys.path.insert(0, str(Path(__file__).parents[1] / "apps" / "api"))

from app.core.config import get_settings
from app.db.session import async_session_factory, dispose_database_engine
from app.services.job_recovery import JobRecoveryService


async def main() -> int:
    parser = argparse.ArgumentParser(description="Recover stale document processing jobs.")
    parser.add_argument("--dry-run", action="store_true", help="Inspect stale jobs without modifying state.")
    parser.add_argument("--timeout-seconds", type=int, default=600, help="Stale heartbeat threshold in seconds.")
    args = parser.parse_args()

    settings = get_settings()
    async with async_session_factory() as session:
        recovery_service = JobRecoveryService(session, settings)
        result = await recovery_service.recover_stale_jobs(
            stale_timeout_seconds=args.timeout_seconds,
            dry_run=args.dry_run,
        )

    print(
        f"[STALE JOB RECOVERY SUMMARY]\n"
        f"  Stale Jobs Found : {result.stale_jobs_found}\n"
        f"  Jobs Retried    : {result.jobs_retried}\n"
        f"  Jobs Failed     : {result.jobs_failed}\n"
        f"  Dry Run Mode    : {args.dry_run}"
    )

    await dispose_database_engine()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
