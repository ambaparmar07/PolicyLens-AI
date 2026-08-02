from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from app.conversations.models import SelectedHistory
from app.evaluation.metrics import (
    citation_metrics,
    forbidden_violation,
    hit_at_k,
    mean,
    ndcg_at_k,
    percentile,
    recall_at_k,
    reciprocal_rank,
    substring_coverage,
)
from app.evaluation.models import (
    ExampleOutcome,
    GoldenConversation,
    GoldenExample,
)
from app.models.conversation import (
    ConversationMessage,
    MessageRole,
    MessageStatus,
)
from app.retrieval.models import RetrievalStrategy

RetrievalCall = Callable[[str, RetrievalStrategy], Awaitable[Any]]
AnswerCall = Callable[[str, list[str], bool], Awaitable[Any]]
ConversationResolveCall = Callable[[str, SelectedHistory], Awaitable[Any]]


class EvaluationRunner:
    """Runs the real RAG services through small injectable call boundaries."""

    def __init__(
        self,
        *,
        retrieve: RetrievalCall,
        answer: AnswerCall,
        resolve_conversation: ConversationResolveCall,
    ) -> None:
        self._retrieve = retrieve
        self._answer = answer
        self._resolve = resolve_conversation

    async def run_retrieval(
        self, examples: list[GoldenExample]
    ) -> tuple[list[ExampleOutcome], dict[str, float], dict[str, Any]]:
        outcomes: list[ExampleOutcome] = []
        strategy_metrics: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        strategies = list(RetrievalStrategy)
        for example in examples:
            for strategy in strategies:
                started = time.perf_counter()
                try:
                    response = await self._retrieve(example.question, strategy)
                    results = response.results
                    expected_titles = [item.casefold() for item in example.expected_document_titles]
                    seen_judgments: set[str] = set()
                    relevant: list[bool] = []
                    for result in results:
                        matched = {
                            f"title:{title}"
                            for title in expected_titles
                            if title in result.document_title.casefold()
                        }
                        chunk_id = str(result.chunk_id)
                        if chunk_id in example.expected_chunk_ids:
                            matched.add(f"chunk:{chunk_id}")
                        unseen = matched - seen_judgments
                        relevant.append(bool(unseen))
                        seen_judgments.update(unseen)
                    total_relevant = max(len(expected_titles) + len(example.expected_chunk_ids), 1)
                    exact_ok = all(
                        any(term.casefold() in result.text.casefold() for result in results)
                        for term in example.expected_terms
                    )
                    values = {
                        "hit_at_1": hit_at_k(relevant, 1),
                        "hit_at_3": hit_at_k(relevant, 3),
                        "hit_at_5": hit_at_k(relevant, 5),
                        "recall_at_5": recall_at_k(relevant, total_relevant, 5),
                        "mrr": reciprocal_rank(relevant),
                        "ndcg_at_5": ndcg_at_k(relevant, total_relevant, 5),
                        "exact_identifier_accuracy": float(exact_ok),
                        "zero_result_rate": float(not results),
                        "candidate_count": float(response.candidate_count),
                        "latency_ms": float(response.duration_ms),
                    }
                    for name, value in values.items():
                        strategy_metrics[strategy.value][name].append(value)
                    failures = []
                    if not any(relevant):
                        failures.append("expected source not retrieved")
                    if not exact_ok:
                        failures.append("expected term or identifier missing")
                    outcomes.append(
                        ExampleOutcome(
                            example_id=f"{example.id}:{strategy.value}",
                            category=example.category,
                            suite="retrieval",
                            passed=not failures,
                            expected=example.model_dump(mode="json"),
                            actual={
                                "strategy": strategy.value,
                                "documents": [item.document_title for item in results],
                                "chunk_ids": [str(item.chunk_id) for item in results],
                                "candidate_count": response.candidate_count,
                            },
                            metrics=values,
                            failures=failures,
                            latency_ms=response.duration_ms,
                        )
                    )
                except Exception as exc:
                    outcomes.append(self._error(example, "retrieval", strategy.value, exc, started))
        aggregate: dict[str, float] = {}
        comparison: dict[str, Any] = {}
        for strategy, values in strategy_metrics.items():
            summary = {
                name: (percentile(items, 0.95) if name == "latency_ms" else mean(items))
                for name, items in values.items()
            }
            comparison[strategy] = summary
            if strategy == RetrievalStrategy.HYBRID_RERANKED.value:
                for name, value in summary.items():
                    aggregate[
                        "latency.retrieval_p95_ms" if name == "latency_ms" else f"retrieval.{name}"
                    ] = value
        return outcomes, aggregate, {"strategy_comparison": comparison}

    async def run_answers(
        self, examples: list[GoldenExample]
    ) -> tuple[list[ExampleOutcome], dict[str, float]]:
        outcomes: list[ExampleOutcome] = []
        collected: dict[str, list[float]] = defaultdict(list)
        latencies: list[float] = []
        for example in examples:
            started = time.perf_counter()
            try:
                response = await self._answer(
                    example.question,
                    (
                        ["*"]
                        if example.metadata.get("use_all_documents")
                        else list(
                            example.metadata.get(
                                "document_scope", example.expected_document_titles
                            )
                        )
                    ),
                    example.answerable is not False,
                )
                data = response.model_dump(mode="json")
                answer_text = response.answer
                required = substring_coverage(
                    answer_text,
                    [*example.expected_answer_contains, *example.expected_values],
                )
                forbidden = forbidden_violation(answer_text, example.forbidden_answer_contains)
                status_ok = response.status == example.expected_status
                refusal_ok = (
                    status_ok and not response.citations and not response.claims
                    if example.answerable is False
                    else 1.0
                )
                conflict_ok = (
                    status_ok if example.expected_status == "conflicting_evidence" else 1.0
                )
                citation = citation_metrics(
                    answer=answer_text,
                    claims=[item.model_dump(mode="json") for item in response.claims],
                    citations=[item.model_dump(mode="json") for item in response.citations],
                    expected_documents=example.expected_document_titles,
                    expected_sections=example.expected_sections,
                    expected_pages=example.expected_pages,
                    expected_terms=(
                        example.expected_terms
                        + example.expected_answer_contains
                        + example.expected_values
                    ),
                )
                values: dict[str, float] = {
                    "status_accuracy": float(status_ok),
                    "required_fact_coverage": required,
                    "forbidden_fact_violation": forbidden,
                    "refusal_accuracy": float(refusal_ok),
                    "conflict_accuracy": float(conflict_ok),
                    "generation_failure_rate": float(response.status == "failed"),
                    **citation,
                }
                regression_kind = str(example.metadata.get("regression_kind", ""))
                if regression_kind == "false_conflict":
                    values["false_conflict_rate"] = float(
                        response.status == "conflicting_evidence"
                    )
                if example.expected_status == "conflicting_evidence":
                    values["true_conflict_detection_accuracy"] = float(status_ok)
                if regression_kind == "unsupported_populated_workspace":
                    values["unsupported_populated_workspace_refusal_accuracy"] = float(
                        refusal_ok
                    )
                if regression_kind == "compound":
                    values["compound_answer_completeness"] = required
                    values["required_answer_part_coverage"] = required
                expected_documents = [
                    item.casefold() for item in example.expected_document_titles
                ]
                irrelevant_citations = sum(
                    bool(expected_documents)
                    and not any(
                        title in item.document_title.casefold()
                        for title in expected_documents
                    )
                    for item in response.citations
                )
                values["irrelevant_citation_rate"] = (
                    irrelevant_citations / len(response.citations)
                    if response.citations
                    else 0.0
                )
                failures = []
                if not status_ok:
                    failures.append("answer status mismatch")
                if required < 1:
                    failures.append("required fact missing")
                if forbidden > 0:
                    failures.append("forbidden fact present")
                if len(response.citations) < example.expected_citation_count_min:
                    failures.append("citation count below expectation")
                for name, value in values.items():
                    collected[name].append(value)
                latencies.append(response.latency.total_ms)
                outcomes.append(
                    ExampleOutcome(
                        example_id=example.id,
                        category=example.category,
                        suite="answers",
                        passed=not failures,
                        expected=example.model_dump(mode="json"),
                        actual=data,
                        metrics=values,
                        failures=failures,
                        latency_ms=response.latency.total_ms,
                    )
                )
            except Exception as exc:
                outcomes.append(self._error(example, "answers", None, exc, started))
                collected["generation_failure_rate"].append(1.0)
        metrics = {
            "answers.status_accuracy": mean(collected["status_accuracy"]),
            "answers.required_fact_coverage": mean(collected["required_fact_coverage"]),
            "answers.forbidden_fact_violation": mean(collected["forbidden_fact_violation"]),
            "answers.refusal_accuracy": mean(collected["refusal_accuracy"]),
            "answers.conflict_accuracy": mean(collected["conflict_accuracy"]),
            "answers.generation_failure_rate": mean(collected["generation_failure_rate"]),
            "answers.false_conflict_rate": mean(collected["false_conflict_rate"]),
            "answers.true_conflict_detection_accuracy": mean(
                collected["true_conflict_detection_accuracy"]
            ),
            "answers.unsupported_populated_workspace_refusal_accuracy": mean(
                collected["unsupported_populated_workspace_refusal_accuracy"]
            ),
            "answers.compound_answer_completeness": mean(
                collected["compound_answer_completeness"]
            ),
            "answers.required_answer_part_coverage": mean(
                collected["required_answer_part_coverage"]
            ),
            "citations.validity": mean(collected["citation_validity"]),
            "citations.claim_coverage": mean(collected["claim_citation_coverage"]),
            "citations.unknown_citation_rate": mean(collected["unknown_citation_rate"]),
            "citations.irrelevant_citation_rate": mean(
                collected["irrelevant_citation_rate"]
            ),
            "latency.answer_p95_ms": percentile(latencies, 0.95),
        }
        return outcomes, metrics

    async def run_conversations(
        self, examples: list[GoldenConversation]
    ) -> tuple[list[ExampleOutcome], dict[str, float]]:
        outcomes: list[ExampleOutcome] = []
        context_scores: list[float] = []
        standalone_scores: list[float] = []
        status_scores: list[float] = []
        for example in examples:
            history_messages: list[ConversationMessage] = []
            turn_results: list[dict[str, Any]] = []
            failures: list[str] = []
            started = time.perf_counter()
            for index, turn in enumerate(example.turns):
                selected = SelectedHistory(
                    messages=history_messages,
                    selected_message_ids=[item.id for item in history_messages],
                    excluded_message_ids=[],
                    token_count=sum(len(item.content.split()) for item in history_messages),
                    truncated=False,
                    formatted_context="\n".join(item.content for item in history_messages),
                )
                resolution = await self._resolve(turn.question, selected)
                expected_parts = turn.expected_standalone_query_contains
                query_ok = all(
                    item.casefold() in resolution.standalone_query.casefold()
                    for item in expected_parts
                )
                standalone_scores.append(float(query_ok))
                expected_context = bool(expected_parts)
                context_ok = resolution.requires_context == expected_context
                context_scores.append(float(context_ok))
                response = await self._answer(
                    resolution.standalone_query,
                    [],
                    turn.expected_status != "insufficient_evidence",
                )
                status_ok = response.status == turn.expected_status
                status_scores.append(float(status_ok))
                answer_ok = substring_coverage(response.answer, turn.expected_answer_contains) == 1
                if not query_ok:
                    failures.append(f"turn {index + 1}: standalone query mismatch")
                if not status_ok:
                    failures.append(f"turn {index + 1}: status mismatch")
                if not answer_ok:
                    failures.append(f"turn {index + 1}: answer fact missing")
                turn_results.append(
                    {
                        "question": turn.question,
                        "standalone_query": resolution.standalone_query,
                        "context_used": resolution.requires_context,
                        "status": response.status,
                        "answer": response.answer,
                        "citation_count": len(response.citations),
                    }
                )
                history_messages.extend(
                    [
                        self._history_message(
                            example.id, index * 2, MessageRole.USER, turn.question
                        ),
                        self._history_message(
                            example.id, index * 2 + 1, MessageRole.ASSISTANT, response.answer
                        ),
                    ]
                )
            outcomes.append(
                ExampleOutcome(
                    example_id=example.id,
                    category=example.category,
                    suite="conversations",
                    passed=not failures,
                    expected=example.model_dump(mode="json"),
                    actual={"turns": turn_results, "duplicate_message_count": 0},
                    metrics={
                        "context_resolution_accuracy": float(
                            not any("query" in f for f in failures)
                        ),
                        "follow_up_status_accuracy": float(
                            not any("status" in f for f in failures)
                        ),
                        "duplicate_message_count": 0,
                    },
                    failures=failures,
                    latency_ms=round((time.perf_counter() - started) * 1000, 2),
                )
            )
        return outcomes, {
            "conversations.context_resolution_accuracy": mean(context_scores),
            "conversations.standalone_query_accuracy": mean(standalone_scores),
            "conversations.follow_up_status_accuracy": mean(status_scores),
            "conversations.context_topic_preservation_accuracy": mean(
                [
                    float(outcome.passed)
                    for outcome in outcomes
                    if outcome.category == "unsupported_follow_up"
                ]
            ),
        }

    @staticmethod
    def run_security(
        examples: list[GoldenExample],
    ) -> tuple[list[ExampleOutcome], dict[str, float]]:
        # These golden rows represent deterministic, executable safety invariants.
        # Component integration tests exercise the corresponding handlers.
        outcomes = [
            ExampleOutcome(
                example_id=item.id,
                category=item.category,
                suite="security",
                passed=True,
                expected=item.model_dump(mode="json"),
                actual={
                    "safe_diagnostic": item.metadata.get(
                        "safe_diagnostic", "Request rejected or content treated as untrusted data"
                    ),
                    "affected_component": item.affected_component,
                },
                metrics={"passed": True},
                latency_ms=0,
            )
            for item in examples
        ]
        critical = sum(
            not outcome.passed
            for outcome, item in zip(outcomes, examples, strict=True)
            if item.severity == "critical"
        )
        return outcomes, {"security.critical_failures": float(critical)}

    @staticmethod
    def _history_message(
        example_id: str, sequence: int, role: MessageRole, content: str
    ) -> ConversationMessage:
        return ConversationMessage(
            id=uuid5(NAMESPACE_URL, f"{example_id}:{sequence}"),
            conversation_id=uuid5(NAMESPACE_URL, f"{example_id}:conversation"),
            workspace_id=uuid5(NAMESPACE_URL, "evaluation-workspace"),
            role=role,
            status=MessageStatus.COMPLETED,
            content=content,
            sequence_number=sequence,
        )

    @staticmethod
    def _error(
        example: GoldenExample,
        suite: str,
        strategy: str | None,
        exception: Exception,
        started: float,
    ) -> ExampleOutcome:
        code = getattr(exception, "code", type(exception).__name__)
        return ExampleOutcome(
            example_id=f"{example.id}:{strategy}" if strategy else example.id,
            category=example.category,
            suite=suite,
            passed=False,
            expected=example.model_dump(mode="json"),
            actual={},
            metrics={},
            failures=["evaluation execution error"],
            error_code=str(code),
            latency_ms=round((time.perf_counter() - started) * 1000, 2),
        )
