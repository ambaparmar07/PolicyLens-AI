"""Add persistent RAG evaluation runs, examples, and metrics.

Revision ID: 20260729_0006
Revises: 20260728_0005
Create Date: 2026-07-29 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260729_0006"
down_revision: str | None = "20260728_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

run_status = postgresql.ENUM(
    "pending",
    "running",
    "passed",
    "failed",
    "errored",
    "cancelled",
    name="evaluation_run_status",
    create_type=False,
)


def upgrade() -> None:
    run_status.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "evaluation_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("run_type", sa.String(30), nullable=False),
        sa.Column("git_commit", sa.String(64)),
        sa.Column("git_branch", sa.String(255)),
        sa.Column("dataset_version", sa.String(100), nullable=False),
        sa.Column("threshold_version", sa.String(100), nullable=False),
        sa.Column("prompt_versions_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("model_versions_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("configuration_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("status", run_status, nullable=False, server_default="pending"),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("total_examples", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("passed_examples", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_examples", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("summary_metrics_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column(
            "threshold_results_json", postgresql.JSONB(), nullable=False, server_default="[]"
        ),
        sa.Column(
            "baseline_comparison_json", postgresql.JSONB(), nullable=False, server_default="{}"
        ),
        sa.Column("baseline_run_id", postgresql.UUID(as_uuid=True)),
        sa.Column("is_baseline", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("error_code", sa.String(100)),
        sa.Column("error_message", sa.Text()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["baseline_run_id"], ["evaluation_runs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "run_type",
        "git_commit",
        "dataset_version",
        "status",
        "baseline_run_id",
        "is_baseline",
        "created_at",
    ):
        op.create_index(f"ix_evaluation_runs_{column}", "evaluation_runs", [column])
    op.create_table(
        "evaluation_examples",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evaluation_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("example_id", sa.String(100), nullable=False),
        sa.Column("category", sa.String(100), nullable=False),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("expected_json", postgresql.JSONB(), nullable=False),
        sa.Column("actual_json", postgresql.JSONB(), nullable=False),
        sa.Column("metrics_json", postgresql.JSONB(), nullable=False),
        sa.Column("failures_json", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("error_code", sa.String(100)),
        sa.Column("latency_ms", sa.Float(), nullable=False, server_default="0"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["evaluation_run_id"], ["evaluation_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "evaluation_run_id", "example_id", name="uq_evaluation_examples_run_example"
        ),
    )
    for column in ("evaluation_run_id", "example_id", "category"):
        op.create_index(f"ix_evaluation_examples_{column}", "evaluation_examples", [column])
    op.create_table(
        "evaluation_metric_values",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("evaluation_run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("metric_name", sa.String(200), nullable=False),
        sa.Column("metric_scope", sa.String(100), nullable=False),
        sa.Column("metric_value", sa.Float(), nullable=False),
        sa.Column("threshold", sa.Float()),
        sa.Column("passed", sa.Boolean(), nullable=False),
        sa.Column("severity", sa.String(30), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.ForeignKeyConstraint(["evaluation_run_id"], ["evaluation_runs.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "evaluation_run_id",
            "metric_name",
            "metric_scope",
            name="uq_evaluation_metric_run_name_scope",
        ),
    )
    for column in ("evaluation_run_id", "metric_name"):
        op.create_index(
            f"ix_evaluation_metric_values_{column}", "evaluation_metric_values", [column]
        )


def downgrade() -> None:
    op.drop_table("evaluation_metric_values")
    op.drop_table("evaluation_examples")
    op.drop_table("evaluation_runs")
    run_status.drop(op.get_bind(), checkfirst=True)
