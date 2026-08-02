import argparse
import asyncio
import json
from uuid import UUID

from sqlalchemy import select

from app.db.session import AsyncSessionFactory, dispose_database_engine
from app.models.evaluation import EvaluationExample, EvaluationRun


async def run(run_id: UUID, example_id: str) -> int:
    async with AsyncSessionFactory() as session:
        row = (
            await session.execute(
                select(EvaluationExample, EvaluationRun)
                .join(EvaluationRun, EvaluationRun.id == EvaluationExample.evaluation_run_id)
                .where(
                    EvaluationExample.evaluation_run_id == run_id,
                    EvaluationExample.example_id == example_id,
                )
            )
        ).one_or_none()
        if row is None:
            raise RuntimeError("Saved evaluation example not found")
        example, run_record = row
        print(
            json.dumps(
                {
                    "example_id": example.example_id,
                    "saved_configuration": run_record.configuration_json,
                    "expected": example.expected_json,
                    "actual": example.actual_json,
                    "metrics": example.metrics_json,
                    "failures": example.failures_json,
                    "replay_mode": "deterministic_saved_diagnostics",
                },
                indent=2,
            )
        )
    await dispose_database_engine()
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", type=UUID, required=True)
    parser.add_argument("--example-id", required=True)
    args = parser.parse_args()
    raise SystemExit(asyncio.run(run(args.run_id, args.example_id)))
