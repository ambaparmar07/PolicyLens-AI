import asyncio

from app.core.config import get_settings
from app.db.session import AsyncSessionFactory, dispose_database_engine
from app.services.evaluation import EvaluationService


async def run() -> int:
    async with AsyncSessionFactory() as session:
        record = await EvaluationService(session, get_settings()).baseline()
        print(f"{record.id} {record.dataset_version} {record.status.value}")
        for name, value in sorted(record.summary_metrics_json.items()):
            print(f"{name:<45} {value}")
    await dispose_database_engine()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
