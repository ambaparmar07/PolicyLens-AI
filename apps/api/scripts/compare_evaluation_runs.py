import argparse
import asyncio
from uuid import UUID

from app.core.config import get_settings
from app.db.session import AsyncSessionFactory, dispose_database_engine
from app.services.evaluation import EvaluationService


async def run(current_id: UUID, baseline_id: UUID) -> int:
    async with AsyncSessionFactory() as session:
        service = EvaluationService(session, get_settings())
        current = await service.get(current_id)
        baseline = await service.get(baseline_id)
        comparison = service.compare_metrics(
            current.summary_metrics_json, baseline.summary_metrics_json
        )
        for name, values in sorted(comparison.items()):
            print(
                f"{name:<45} current={values['current']!s:<10} "
                f"baseline={values['baseline']!s:<10} delta={values['absolute_change']}"
            )
    await dispose_database_engine()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--current", type=UUID, required=True)
    parser.add_argument("--baseline", type=UUID, required=True)
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args.current, args.baseline)))
