from __future__ import annotations

import argparse
import asyncio
import shutil
from pathlib import Path
from uuid import UUID

from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import AsyncSessionFactory, dispose_database_engine
from app.models.workspace import Workspace
from app.services.evaluation import EvaluationService


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run PolicyLens RAG quality evaluation")
    parser.add_argument(
        "--suite",
        choices=("retrieval", "answers", "citations", "conversations", "security", "full"),
        default="full",
    )
    parser.add_argument("--workspace-id", type=UUID)
    parser.add_argument("--dataset-path", type=Path)
    parser.add_argument("--output-json", type=Path)
    parser.add_argument("--output-html", type=Path)
    parser.add_argument("--baseline-run-id", type=UUID)
    parser.add_argument("--fail-on-threshold", action="store_true")
    parser.add_argument("--deterministic-only", action="store_true")
    parser.add_argument("--enable-judge", action="store_true")
    parser.add_argument("--enable-ragas", action="store_true")
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--clear-cache", action="store_true")
    return parser.parse_args()


async def run(args: argparse.Namespace) -> int:
    settings = get_settings()
    if args.dataset_path:
        settings.eval_dataset_path = args.dataset_path
    if args.enable_judge and not settings.eval_llm_judge_enabled:
        print("Judge requested but not configured; deterministic checks remain active")
    if args.enable_ragas and not settings.eval_ragas_enabled:
        print("RAGAS requested but not configured; deterministic checks remain active")
    async with AsyncSessionFactory() as session:
        workspace_id = args.workspace_id
        if workspace_id is None:
            workspace_id = await session.scalar(
                select(Workspace.id).where(Workspace.slug == "evaluation-workspace")
            )
        if workspace_id is None:
            raise RuntimeError("Seed evaluation-workspace or provide --workspace-id")
        service = EvaluationService(session, settings)
        suite = "answers" if args.suite == "citations" else args.suite
        record = await service.execute(
            workspace_id=workspace_id,
            suite=suite,
            baseline_run_id=args.baseline_run_id,
            fail_on_threshold=args.fail_on_threshold,
        )
        source = service._resolve_path(settings.eval_report_directory)  # noqa: SLF001
        if args.output_json:
            args.output_json.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / f"{record.id}.json", args.output_json)
        if args.output_html:
            args.output_html.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / f"{record.id}.html", args.output_html)
        print(f"run_id={record.id} status={record.status.value}")
        print(f"passed={record.passed_examples} failed={record.failed_examples}")
        for item in record.threshold_results_json:
            print(
                f"{item['severity']:<13} {item['metric']:<45} "
                f"{'PASS' if item['passed'] else 'FAIL'} {item['reason']}"
            )
        exit_code = int(args.fail_on_threshold and record.status.value != "passed")
    await dispose_database_engine()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run(parse_args())))
