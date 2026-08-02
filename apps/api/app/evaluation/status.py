from app.models.evaluation import EvaluationRun, EvaluationRunStatus

TRANSITIONS = {
    EvaluationRunStatus.PENDING: {
        EvaluationRunStatus.RUNNING,
        EvaluationRunStatus.CANCELLED,
    },
    EvaluationRunStatus.RUNNING: {
        EvaluationRunStatus.PASSED,
        EvaluationRunStatus.FAILED,
        EvaluationRunStatus.ERRORED,
        EvaluationRunStatus.CANCELLED,
    },
    EvaluationRunStatus.PASSED: set(),
    EvaluationRunStatus.FAILED: set(),
    EvaluationRunStatus.ERRORED: set(),
    EvaluationRunStatus.CANCELLED: set(),
}


def transition_run(record: EvaluationRun, target: EvaluationRunStatus) -> None:
    if target not in TRANSITIONS[record.status]:
        raise ValueError(f"Invalid evaluation transition {record.status.value} -> {target.value}")
    record.status = target
