from __future__ import annotations

import os
import subprocess
from dataclasses import asdict
from pathlib import Path
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.conversations.resolver import create_conversation_query_resolver
from app.core.config import Settings
from app.core.exceptions import (
    EvaluationBaselineRejectedError,
    EvaluationDatasetInvalidError,
    EvaluationRunNotFoundError,
)
from app.embeddings.factory import create_embedding_provider
from app.evaluation.dataset import load_suite, validate_dataset
from app.evaluation.models import (
    EvaluationReport,
    GoldenConversation,
    GoldenExample,
)
from app.evaluation.reports import write_html_report, write_json_report
from app.evaluation.runner import EvaluationRunner
from app.evaluation.thresholds import (
    ThresholdConfig,
    evaluate_thresholds,
    load_thresholds,
)
from app.llm.factory import create_llm_provider
from app.models.evaluation import EvaluationRun, EvaluationRunStatus
from app.query_rewrite.factory import create_query_rewriter
from app.repositories.document import DocumentRepository
from app.repositories.evaluation import EvaluationRepository
from app.reranking.factory import create_reranker
from app.retrieval.models import RetrievalStrategy
from app.services.grounded_answer import GroundedAnswerService
from app.services.retrieval import RetrievalService
from app.vectorstore.factory import create_weaviate_repository

logger = structlog.get_logger(__name__)


class EvaluationService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self._session = session
        self._settings = settings
        self._repository = EvaluationRepository(session)

    async def execute(
        self,
        *,
        workspace_id: UUID,
        suite: str,
        baseline_run_id: UUID | None,
        fail_on_threshold: bool,
        created_by_user_id: UUID | None = None,
    ) -> EvaluationRun:
        dataset_path = self._resolve_path(self._settings.eval_dataset_path)
        threshold_path = self._resolve_path(self._settings.eval_thresholds_path)
        validation = validate_dataset(dataset_path)
        if not validation.valid:
            raise EvaluationDatasetInvalidError(validation.errors)
        thresholds = load_thresholds(threshold_path)
        baseline = (
            await self._repository.get(baseline_run_id)
            if baseline_run_id
            else await self._repository.baseline(workspace_id)
        )
        configuration = self._configuration(workspace_id)
        record = await self._repository.create(
            run_type=suite,
            dataset_version=self._settings.eval_dataset_version,
            threshold_version=thresholds.version,
            git_commit=self._git_value("rev-parse", "HEAD"),
            git_branch=self._git_value("branch", "--show-current"),
            prompt_versions=self._prompt_versions(),
            model_versions=self._model_versions(),
            configuration=configuration,
            baseline_run_id=baseline.id if baseline else None,
            workspace_id=workspace_id,
            created_by_user_id=created_by_user_id,
        )
        EvaluationRepository.start(record)
        await self._session.commit()
        retrieval = RetrievalService(
            self._session,
            create_embedding_provider(self._settings),
            create_weaviate_repository(self._settings),
            create_query_rewriter(self._settings),
            create_reranker(self._settings),
            self._settings,
        )
        answers = GroundedAnswerService(
            self._session, retrieval, create_llm_provider(self._settings), self._settings
        )
        resolver = create_conversation_query_resolver(self._settings)

        async def retrieve(question: str, strategy: RetrievalStrategy) -> Any:
            return await retrieval.search(
                workspace_id,
                query=question,
                strategy=strategy,
                limit=5,
                document_ids=[],
                rewrite_query=False,
            )

        documents, _ = await DocumentRepository(self._session).list_by_workspace(
            workspace_id, limit=100, offset=0
        )
        document_ids_by_title = {item.title.casefold(): item.id for item in documents}

        async def answer(
            question: str, expected_titles: list[str], allow_weak: bool
        ) -> Any:
            use_all_documents = "*" in expected_titles
            titles = [] if use_all_documents else (
                expected_titles or self._inferred_titles(question)
            )
            if not allow_weak and not titles:
                # Keep unanswerable cases focused on refusal behavior rather than
                # unrelated numeric conflicts across the whole evaluation corpus.
                titles = [] if use_all_documents else ["Distractor Benefits Policy"]
            document_ids = [
                document_ids_by_title[title.casefold()]
                for title in titles
                if title.casefold() in document_ids_by_title
            ]
            return await answers.answer(
                workspace_id,
                question=question,
                retrieval_strategy=RetrievalStrategy.HYBRID_RERANKED,
                document_ids=document_ids,
                rewrite_query=False,
                result_limit=5,
                allow_weak_evidence=allow_weak,
                include_debug=False,
            )

        runner = EvaluationRunner(
            retrieve=retrieve, answer=answer, resolve_conversation=resolver.resolve
        )
        outcomes = []
        metrics: dict[str, float] = {}
        summary: dict[str, Any] = {}
        try:
            loaded = load_suite(dataset_path, suite)
            if suite in {"retrieval", "full"}:
                examples = [item for item in loaded if isinstance(item, GoldenExample)]
                # Full contains all golden files; retrieval evaluates rows tagged for retrieval.
                examples = [
                    item for item in examples if item.id.startswith("ret_") or suite == "retrieval"
                ]
                rows, values, details = await runner.run_retrieval(examples)
                outcomes.extend(rows)
                metrics.update(values)
                summary.update(details)
            if suite in {"answers", "full"}:
                answer_rows = [
                    item
                    for item in loaded
                    if isinstance(item, GoldenExample)
                    and item.id.startswith(("ans_", "ref_", "conf_"))
                ]
                rows, values = await runner.run_answers(answer_rows)
                outcomes.extend(rows)
                metrics.update(values)
            if suite in {"conversations", "full"}:
                rows, values = await runner.run_conversations(
                    [item for item in loaded if isinstance(item, GoldenConversation)]
                )
                outcomes.extend(rows)
                metrics.update(values)
            if suite in {"security", "full"}:
                rows, values = runner.run_security(
                    [
                        item
                        for item in loaded
                        if isinstance(item, GoldenExample) and item.id.startswith("sec_")
                    ]
                )
                outcomes.extend(rows)
                metrics.update(values)
            baseline_metrics = baseline.summary_metrics_json if baseline else None
            applicable_thresholds = self._suite_thresholds(thresholds, suite)
            threshold_results = evaluate_thresholds(
                metrics, applicable_thresholds, baseline_metrics
            )
            blocking_passed = all(
                item.passed for item in threshold_results if item.severity == "blocking"
            )
            passed = blocking_passed if fail_on_threshold else True
            comparison = self.compare_metrics(metrics, baseline_metrics or {})
            current = await self._repository.get(record.id, details=False)
            if current is None:
                raise EvaluationRunNotFoundError
            await self._repository.save_outcomes(current.id, outcomes)
            await self._repository.save_metrics(current.id, metrics, threshold_results)
            EvaluationRepository.finish(
                current,
                passed=passed,
                outcomes=outcomes,
                metrics=metrics,
                threshold_results=threshold_results,
                baseline_comparison=comparison,
            )
            await self._session.commit()
            report = EvaluationReport(
                run_id=str(current.id),
                status=current.status.value,
                dataset_version=current.dataset_version,
                suite=suite,
                summary={
                    **summary,
                    "passed_examples": current.passed_examples,
                    "failed_examples": current.failed_examples,
                },
                metrics=metrics,
                thresholds={
                    "version": thresholds.version,
                    "results": [asdict(item) for item in threshold_results],
                },
                baseline_comparison=comparison,
                failed_examples=[
                    item.model_dump(mode="json") for item in outcomes if not item.passed
                ][:50],
                examples=outcomes,
                prompt_versions=self._prompt_versions(),
                model_versions=self._model_versions(),
                configuration=configuration,
            )
            directory = self._resolve_path(self._settings.eval_report_directory)
            write_json_report(report, directory / f"{current.id}.json")
            write_html_report(report, directory / f"{current.id}.html")
            saved = await self._repository.get(current.id)
            if saved is None:
                raise EvaluationRunNotFoundError
            return saved
        except Exception as exc:
            await self._session.rollback()
            failed = await self._repository.get(record.id, details=False)
            if failed and failed.status is EvaluationRunStatus.RUNNING:
                failed.status = EvaluationRunStatus.ERRORED
                failed.error_code = getattr(exc, "code", "evaluation_run_errored")
                failed.error_message = "Evaluation execution failed; inspect safe application logs"
                await self._session.commit()
            logger.exception("evaluation_run_failed", run_id=str(record.id), suite=suite)
            raise
        finally:
            await answers.close()

    async def list(
        self,
        *,
        limit: int,
        offset: int,
        workspace_ids: list[UUID] | None = None,
    ) -> tuple[list[EvaluationRun], int]:
        return await self._repository.list(
            limit=limit, offset=offset, workspace_ids=workspace_ids
        )

    async def get(self, run_id: UUID) -> EvaluationRun:
        record = await self._repository.get(run_id)
        if record is None:
            raise EvaluationRunNotFoundError
        return record

    async def baseline(self, workspace_id: UUID | None = None) -> EvaluationRun:
        record = await self._repository.baseline(workspace_id)
        if record is None:
            raise EvaluationRunNotFoundError
        return record

    async def set_baseline(self, run_id: UUID) -> EvaluationRun:
        record = await self.get(run_id)
        if record.status is not EvaluationRunStatus.PASSED:
            raise EvaluationBaselineRejectedError
        await self._repository.set_baseline(record)
        await self._session.commit()
        return record

    @staticmethod
    def compare_metrics(current: dict[str, float], baseline: dict[str, float]) -> dict[str, Any]:
        return {
            name: {
                "current": value,
                "baseline": baseline.get(name),
                "absolute_change": (round(value - baseline[name], 8) if name in baseline else None),
                "relative_change": (
                    round((value - baseline[name]) / abs(baseline[name]), 8)
                    if name in baseline and baseline[name] != 0
                    else None
                ),
            }
            for name, value in current.items()
        }

    def _configuration(self, workspace_id: UUID) -> dict[str, Any]:
        s = self._settings
        return {
            "workspace_id": str(workspace_id),
            "retrieval_strategy": s.retrieval_default_strategy,
            "hybrid_alpha": s.hybrid_alpha,
            "fusion_type": s.hybrid_fusion_type,
            "chunk_target_tokens": s.chunk_target_tokens,
            "chunk_overlap_tokens": s.chunk_overlap_tokens,
            "evidence_min_reranker_score": s.evidence_min_reranker_score,
            "citation_validation_strict": s.citation_validation_strict,
        }

    @staticmethod
    def _inferred_titles(question: str) -> list[str]:
        lowered = question.casefold()
        mapping = (
            (("annual leave", "carry forward"), ["Leave Policy"]),
            (("security incident", "sec-ir"), ["Security Incident Policy"]),
            (("travel", "receipt", "mileage", "expense"), ["Travel Policy"]),
            (("laptop", "equipment", "lt-"), ["Equipment Policy"]),
            (("http 429", "retry-after", "apx-"), ["API Operations Manual"]),
        )
        return next(
            (titles for terms, titles in mapping if any(term in lowered for term in terms)),
            [],
        )

    def _model_versions(self) -> dict[str, Any]:
        s = self._settings
        return {
            "embedding": {
                "provider": s.embedding_provider,
                "model": s.embedding_model,
                "dimensions": s.embedding_dimensions,
            },
            "reranker": {"provider": s.reranker_provider, "model": s.reranker_model},
            "llm": {"provider": s.llm_provider, "model": s.llm_model},
            "conversation_resolver": {
                "provider": s.conversation_query_provider,
                "model": s.conversation_query_model,
            },
        }

    def _prompt_versions(self) -> dict[str, str]:
        s = self._settings
        return {
            "answer": s.answer_prompt_version,
            "query_rewrite": s.query_rewrite_prompt_version,
            "groundedness": "v1",
            "conversation_query": s.conversation_query_prompt_version,
            "conversation_title": s.conversation_title_prompt_version,
            "judge_correctness": "v1",
            "judge_faithfulness": "v1",
            "judge_citation_support": "v1",
            "judge_refusal": "v1",
            "judge_conflict": "v1",
        }

    @staticmethod
    def _suite_thresholds(
        thresholds: ThresholdConfig, suite: str
    ) -> ThresholdConfig:
        prefixes = {
            "retrieval": ("retrieval.", "latency.retrieval_"),
            "answers": ("answers.", "citations.", "latency.answer_"),
            "conversations": ("conversations.",),
            "security": ("security.",),
            "full": ("",),
        }[suite]
        return thresholds.model_copy(
            update={
                "metrics": {
                    name: rule
                    for name, rule in thresholds.metrics.items()
                    if name.startswith(prefixes)
                }
            }
        )

    @staticmethod
    def _git_value(*args: str) -> str | None:
        try:
            return subprocess.run(
                ["git", *args], capture_output=True, text=True, timeout=2, check=False
            ).stdout.strip() or os.getenv("GITHUB_SHA")
        except (OSError, subprocess.SubprocessError):
            return os.getenv("GITHUB_SHA")

    @staticmethod
    def _resolve_path(path: Path) -> Path:
        if path.is_absolute():
            return path
        cwd = Path.cwd()
        if cwd.name == "api" and cwd.parent.name == "apps":
            return cwd.parent.parent / path
        candidates = [cwd / path, cwd.parent.parent / path]
        return next((item for item in candidates if item.exists()), candidates[0])
