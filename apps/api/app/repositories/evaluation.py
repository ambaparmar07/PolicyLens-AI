from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.evaluation.models import ExampleOutcome
from app.evaluation.thresholds import ThresholdResult
from app.models.evaluation import (
    EvaluationExample,
    EvaluationMetricValue,
    EvaluationRun,
    EvaluationRunStatus,
)


class EvaluationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        *,
        run_type: str,
        dataset_version: str,
        threshold_version: str,
        git_commit: str | None,
        git_branch: str | None,
        prompt_versions: dict[str, Any],
        model_versions: dict[str, Any],
        configuration: dict[str, Any],
        baseline_run_id: UUID | None,
        workspace_id: UUID | None = None,
        created_by_user_id: UUID | None = None,
    ) -> EvaluationRun:
        record = EvaluationRun(
            run_type=run_type,
            dataset_version=dataset_version,
            threshold_version=threshold_version,
            git_commit=git_commit,
            git_branch=git_branch,
            prompt_versions_json=prompt_versions,
            model_versions_json=model_versions,
            configuration_json=configuration,
            baseline_run_id=baseline_run_id,
            workspace_id=workspace_id,
            created_by_user_id=created_by_user_id,
        )
        self._session.add(record)
        await self._session.flush()
        return record

    async def get(self, run_id: UUID, *, details: bool = True) -> EvaluationRun | None:
        query = select(EvaluationRun).where(EvaluationRun.id == run_id)
        if details:
            query = query.options(
                selectinload(EvaluationRun.examples),
                selectinload(EvaluationRun.metric_values),
            )
        return (await self._session.execute(query)).scalar_one_or_none()

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        workspace_ids: list[UUID] | None = None,
    ) -> tuple[list[EvaluationRun], int]:
        query = select(EvaluationRun)
        count_query = select(func.count()).select_from(EvaluationRun)
        if workspace_ids is not None:
            query = query.where(EvaluationRun.workspace_id.in_(workspace_ids))
            count_query = count_query.where(EvaluationRun.workspace_id.in_(workspace_ids))
        rows = await self._session.execute(
            query
            .order_by(EvaluationRun.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        total = await self._session.scalar(count_query)
        return list(rows.scalars()), total or 0

    async def baseline(self, workspace_id: UUID | None = None) -> EvaluationRun | None:
        query = select(EvaluationRun).where(EvaluationRun.is_baseline.is_(True))
        if workspace_id is not None:
            query = query.where(EvaluationRun.workspace_id == workspace_id)
        return (
            await self._session.execute(
                query.order_by(EvaluationRun.created_at.desc()).limit(1)
            )
        ).scalar_one_or_none()

    async def set_baseline(self, record: EvaluationRun) -> None:
        await self._session.execute(
            update(EvaluationRun)
            .where(
                EvaluationRun.is_baseline.is_(True),
                EvaluationRun.workspace_id == record.workspace_id,
            )
            .values(is_baseline=False)
        )
        record.is_baseline = True
        await self._session.flush()

    async def save_outcomes(self, run_id: UUID, outcomes: list[ExampleOutcome]) -> None:
        self._session.add_all(
            [
                EvaluationExample(
                    evaluation_run_id=run_id,
                    example_id=item.example_id,
                    category=item.category,
                    status="passed" if item.passed else "failed",
                    expected_json=item.expected,
                    actual_json=item.actual,
                    metrics_json=item.metrics,
                    failures_json=item.failures,
                    error_code=item.error_code,
                    latency_ms=item.latency_ms,
                )
                for item in outcomes
            ]
        )
        await self._session.flush()

    async def save_metrics(
        self, run_id: UUID, metrics: dict[str, float], results: list[ThresholdResult]
    ) -> None:
        by_name = {item.metric: item for item in results}
        self._session.add_all(
            [
                EvaluationMetricValue(
                    evaluation_run_id=run_id,
                    metric_name=name,
                    metric_scope=name.split(".", 1)[0],
                    metric_value=value,
                    threshold=by_name[name].threshold if name in by_name else None,
                    passed=by_name[name].passed if name in by_name else True,
                    severity=by_name[name].severity if name in by_name else "informational",
                )
                for name, value in metrics.items()
            ]
        )
        await self._session.flush()

    @staticmethod
    def start(record: EvaluationRun) -> None:
        record.status = EvaluationRunStatus.RUNNING
        record.started_at = datetime.now(UTC)

    @staticmethod
    def finish(
        record: EvaluationRun,
        *,
        passed: bool,
        outcomes: list[ExampleOutcome],
        metrics: dict[str, float],
        threshold_results: list[ThresholdResult],
        baseline_comparison: dict[str, Any],
    ) -> None:
        record.status = EvaluationRunStatus.PASSED if passed else EvaluationRunStatus.FAILED
        record.completed_at = datetime.now(UTC)
        record.total_examples = len(outcomes)
        record.passed_examples = sum(item.passed for item in outcomes)
        record.failed_examples = len(outcomes) - record.passed_examples
        record.summary_metrics_json = metrics
        record.threshold_results_json = [asdict(item) for item in threshold_results]
        record.baseline_comparison_json = baseline_comparison
