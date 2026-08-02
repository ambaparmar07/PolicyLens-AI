from pathlib import Path

import pytest

from app.evaluation.cache import configuration_hash, evaluation_cache_key
from app.evaluation.dataset import validate_dataset
from app.evaluation.metrics import (
    citation_metrics,
    deterministic_groundedness,
    hit_at_k,
    ndcg_at_k,
    recall_at_k,
    reciprocal_rank,
)
from app.evaluation.models import EvaluationReport
from app.evaluation.reports import write_html_report, write_json_report
from app.evaluation.status import transition_run
from app.evaluation.thresholds import (
    ThresholdConfig,
    ThresholdRule,
    evaluate_thresholds,
    load_thresholds,
)
from app.models.evaluation import EvaluationRun, EvaluationRunStatus

ROOT = next(
    candidate
    for candidate in (Path.cwd(), *Path(__file__).parents)
    if (candidate / "data/evaluation/golden").is_dir()
)


def test_golden_dataset_has_regression_expansion_and_unique_examples() -> None:
    result = validate_dataset(ROOT / "data/evaluation/golden")
    assert result.valid, result.errors
    assert result.example_count == 65
    assert len(result.dataset_hash) == 64


def test_dataset_duplicate_ids_are_rejected(tmp_path: Path) -> None:
    golden = ROOT / "data/evaluation/golden"
    for source in golden.glob("*.jsonl"):
        (tmp_path / source.name).write_bytes(source.read_bytes())
    first = (tmp_path / "retrieval.jsonl").read_text(encoding="utf-8").splitlines()[0]
    with (tmp_path / "answers.jsonl").open("a", encoding="utf-8") as target:
        target.write(f"\n{first}\n")
    result = validate_dataset(tmp_path)
    assert not result.valid
    assert any("duplicate id" in item for item in result.errors)


@pytest.mark.parametrize(
    ("relevance", "expected"),
    [([True, False], 1.0), ([False, True], 0.5), ([False, False], 0.0)],
)
def test_reciprocal_rank(relevance: list[bool], expected: float) -> None:
    assert reciprocal_rank(relevance) == expected


def test_hit_recall_and_binary_ndcg() -> None:
    relevant = [False, True, False, True]
    assert hit_at_k(relevant, 1) == 0
    assert hit_at_k(relevant, 3) == 1
    assert recall_at_k(relevant, 2, 3) == 0.5
    assert 0 < ndcg_at_k(relevant, 2, 4) < 1
    assert ndcg_at_k([True, True], 2, 2) == 1


def test_citation_metrics_detect_unknown_and_orphan_ids() -> None:
    metrics = citation_metrics(
        answer="Fact [C1] [C9]",
        claims=[{"citation_ids": ["C1", "C9"]}],
        citations=[
            {
                "citation_id": "C1",
                "quoted_text": "20 days",
                "document_title": "Leave Policy",
                "section_title": "Annual Leave",
            },
            {"citation_id": "C2", "quoted_text": "other", "document_title": "Other"},
        ],
        expected_documents=["Leave Policy"],
        expected_sections=["Annual Leave"],
        expected_terms=["20 days"],
    )
    assert metrics["unknown_citation_rate"] == 0.5
    assert metrics["orphan_citation_rate"] == 0.5
    assert metrics["citation_document_accuracy"] == 1


def test_deterministic_groundedness_checks_values_dates_and_identifiers() -> None:
    result = deterministic_groundedness(
        "SEC-IR-042 requires action in 24 hours on 2026-07-29.",
        "Policy SEC-IR-042 requires action in 24 hours on 2026-07-29.",
    )
    assert result["number_overlap"] == 1
    assert result["date_overlap"] == 1
    assert result["identifier_overlap"] == 1


def test_threshold_minimum_maximum_and_tolerance() -> None:
    config = ThresholdConfig(
        version="v1",
        tolerance=1e-6,
        metrics={
            "retrieval.hit_at_3": ThresholdRule(minimum=0.9),
            "retrieval.zero_result_rate": ThresholdRule(maximum=0.05),
        },
    )
    result = evaluate_thresholds(
        {"retrieval.hit_at_3": 0.8999999, "retrieval.zero_result_rate": 0.051},
        config,
    )
    assert result[0].passed
    assert not result[1].passed


def test_threshold_regression_detection() -> None:
    config = ThresholdConfig(
        version="v1",
        metrics={"retrieval.hit_at_3": ThresholdRule(minimum=0.8, max_absolute_regression=0.03)},
    )
    result = evaluate_thresholds(
        {"retrieval.hit_at_3": 0.9},
        config,
        {"retrieval.hit_at_3": 0.95},
    )
    assert not result[0].passed
    assert "regression" in result[0].reason


def test_unknown_threshold_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "thresholds.yaml"
    path.write_text(
        '{"version":"v1","metrics":{"made.up":{"minimum":0.5}}}',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Unknown"):
        load_thresholds(path)


def test_repository_threshold_file_loads() -> None:
    config = load_thresholds(ROOT / "config/evaluation_thresholds.yaml")
    assert config.version == "v1"
    assert config.metrics["citations.validity"].severity == "blocking"
    assert config.metrics["latency.answer_p95_ms"].severity == "advisory"


def test_configuration_hash_is_stable_and_redacts_keys() -> None:
    first = configuration_hash({"model": "x", "api_key": "one"})
    second = configuration_hash({"api_key": "two", "model": "x"})
    assert first == second
    assert first != configuration_hash({"model": "y"})


def test_cache_key_changes_for_prompt_or_document() -> None:
    common = {
        "example_id": "ans_1",
        "model_version": "m1",
        "configuration": {"alpha": 0.6},
    }
    first = evaluation_cache_key(**common, document_version="d1", prompt_version="v1")
    assert first != evaluation_cache_key(**common, document_version="d2", prompt_version="v1")
    assert first != evaluation_cache_key(**common, document_version="d1", prompt_version="v2")


def test_evaluation_run_transitions() -> None:
    record = EvaluationRun(
        run_type="full",
        dataset_version="v1",
        threshold_version="v1",
        status=EvaluationRunStatus.PENDING,
    )
    transition_run(record, EvaluationRunStatus.RUNNING)
    transition_run(record, EvaluationRunStatus.PASSED)
    with pytest.raises(ValueError, match="Invalid"):
        transition_run(record, EvaluationRunStatus.RUNNING)


def test_json_and_html_reports_are_self_contained(tmp_path: Path) -> None:
    report = EvaluationReport(
        run_id="run-1",
        status="passed",
        dataset_version="v1",
        suite="full",
        summary={},
        metrics={"retrieval.hit_at_3": 1.0},
        thresholds={"results": []},
        baseline_comparison={},
        failed_examples=[],
        examples=[],
        prompt_versions={"answer": "v1"},
        model_versions={"llm": "deterministic"},
        configuration={"alpha": 0.6},
    )
    json_path = write_json_report(report, tmp_path / "report.json")
    html_path = write_html_report(report, tmp_path / "report.html")
    assert '"run_id": "run-1"' in json_path.read_text(encoding="utf-8")
    rendered = html_path.read_text(encoding="utf-8")
    assert "<!doctype html>" in rendered
    assert "PolicyLens AI RAG evaluation" in rendered
