from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field


class ThresholdRule(BaseModel):
    minimum: float | None = None
    maximum: float | None = None
    max_absolute_regression: float | None = Field(default=None, ge=0)
    max_relative_regression: float | None = Field(default=None, ge=0)
    severity: Literal["blocking", "advisory", "informational"] = "blocking"


class ThresholdConfig(BaseModel):
    version: str
    metrics: dict[str, ThresholdRule]
    tolerance: float = Field(default=1e-6, ge=0)


@dataclass(frozen=True, slots=True)
class ThresholdResult:
    metric: str
    value: float
    passed: bool
    severity: str
    threshold: float | None
    reason: str


KNOWN_METRICS = {
    "retrieval.hit_at_1",
    "retrieval.hit_at_3",
    "retrieval.hit_at_5",
    "retrieval.recall_at_5",
    "retrieval.mrr",
    "retrieval.ndcg_at_5",
    "retrieval.exact_identifier_accuracy",
    "retrieval.zero_result_rate",
    "answers.status_accuracy",
    "answers.required_fact_coverage",
    "answers.forbidden_fact_violation",
    "answers.refusal_accuracy",
    "answers.conflict_accuracy",
    "answers.generation_failure_rate",
    "answers.false_conflict_rate",
    "answers.true_conflict_detection_accuracy",
    "answers.unsupported_populated_workspace_refusal_accuracy",
    "answers.compound_answer_completeness",
    "answers.required_answer_part_coverage",
    "citations.validity",
    "citations.claim_coverage",
    "citations.unknown_citation_rate",
    "citations.irrelevant_citation_rate",
    "conversations.context_resolution_accuracy",
    "conversations.standalone_query_accuracy",
    "conversations.follow_up_status_accuracy",
    "conversations.context_topic_preservation_accuracy",
    "security.critical_failures",
    "latency.retrieval_p95_ms",
    "latency.answer_p95_ms",
}


def load_thresholds(path: Path) -> ThresholdConfig:
    # JSON is deliberately used as a strict YAML 1.2 subset, avoiding a runtime
    # YAML parser in the small API image.
    raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    config = ThresholdConfig.model_validate(raw)
    unknown = set(config.metrics) - KNOWN_METRICS
    if unknown:
        raise ValueError(f"Unknown evaluation thresholds: {sorted(unknown)}")
    for name, rule in config.metrics.items():
        if rule.minimum is None and rule.maximum is None:
            raise ValueError(f"{name}: minimum or maximum is required")
        if rule.minimum is not None and rule.maximum is not None:
            if rule.minimum > rule.maximum:
                raise ValueError(f"{name}: minimum exceeds maximum")
    return config


def evaluate_thresholds(
    metrics: dict[str, float],
    config: ThresholdConfig,
    baseline: dict[str, float] | None = None,
) -> list[ThresholdResult]:
    results: list[ThresholdResult] = []
    for name, rule in config.metrics.items():
        if name not in metrics:
            results.append(
                ThresholdResult(name, math.nan, False, rule.severity, None, "metric missing")
            )
            continue
        value = metrics[name]
        passed = True
        reasons: list[str] = []
        threshold: float | None = None
        if rule.minimum is not None:
            threshold = rule.minimum
            if value + config.tolerance < rule.minimum:
                passed = False
                reasons.append(f"{value:.6g} is below {rule.minimum:.6g}")
        if rule.maximum is not None:
            threshold = rule.maximum
            if value - config.tolerance > rule.maximum:
                passed = False
                reasons.append(f"{value:.6g} exceeds {rule.maximum:.6g}")
        previous = baseline.get(name) if baseline else None
        if previous is not None:
            decline = _decline(value, previous, rule.maximum is not None)
            if (
                rule.max_absolute_regression is not None
                and decline - config.tolerance > rule.max_absolute_regression
            ):
                passed = False
                reasons.append(f"absolute regression {decline:.6g}")
            relative = decline / max(abs(previous), config.tolerance or 1e-12)
            if (
                rule.max_relative_regression is not None
                and relative - config.tolerance > rule.max_relative_regression
            ):
                passed = False
                reasons.append(f"relative regression {relative:.2%}")
        results.append(
            ThresholdResult(
                name, value, passed, rule.severity, threshold, "; ".join(reasons) or "passed"
            )
        )
    return results


def _decline(current: float, previous: float, lower_is_better: bool) -> float:
    return max(current - previous, 0.0) if lower_is_better else max(previous - current, 0.0)
