import argparse
import asyncio
from uuid import UUID

from app.core.config import get_settings
from app.db.session import AsyncSessionFactory, dispose_database_engine
from app.services.evaluation import EvaluationService


async def run(run_id: UUID) -> int:
    async with AsyncSessionFactory() as session:
        record = await EvaluationService(session, get_settings()).set_baseline(run_id)
        print(f"Baseline set: {record.id} ({record.dataset_version})")
    await dispose_database_engine()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", type=UUID, required=True)
    raise SystemExit(asyncio.run(run(parser.parse_args().run_id)))
