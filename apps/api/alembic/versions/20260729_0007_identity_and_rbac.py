"""Add users, workspace RBAC, invitations, ownership, and audit events.

Revision ID: 20260729_0007
Revises: 20260729_0006
Create Date: 2026-07-29 17:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260729_0007"
down_revision: str | None = "20260729_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def enum(name: str, *values: str) -> postgresql.ENUM:
    return postgresql.ENUM(*values, name=name, create_type=False)


user_status = enum("user_status", "active", "suspended", "deleted")
workspace_role = enum("workspace_role", "owner", "admin", "member", "viewer")
membership_status = enum(
    "membership_status", "invited", "active", "suspended", "removed"
)
invitation_status = enum(
    "invitation_status", "pending", "accepted", "revoked", "expired"
)
invitation_role = enum(
    "workspace_invitation_role", "owner", "admin", "member", "viewer"
)


def upgrade() -> None:
    bind = op.get_bind()
    for enum_type in (
        user_status,
        workspace_role,
        membership_status,
        invitation_status,
        invitation_role,
    ):
        enum_type.create(bind, checkfirst=True)

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("external_subject", sa.String(255), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("display_name", sa.String(200)),
        sa.Column("avatar_url", sa.String(2048)),
        sa.Column("status", user_status, nullable=False, server_default="active"),
        sa.Column("last_login_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("email = lower(email)", name="email_normalized"),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("external_subject", "email", "status"):
        op.create_index(
            f"ix_users_{column}",
            "users",
            [column],
            unique=column in {"external_subject", "email"},
        )

    op.create_table(
        "workspace_memberships",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", workspace_role, nullable=False),
        sa.Column(
            "status", membership_status, nullable=False, server_default="active"
        ),
        sa.Column("invited_by_user_id", postgresql.UUID(as_uuid=True)),
        sa.Column("joined_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["invited_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_workspace_memberships_workspace_user",
        "workspace_memberships",
        ["workspace_id", "user_id"],
        unique=True,
    )
    for column in ("workspace_id", "user_id", "role", "status"):
        op.create_index(
            f"ix_workspace_memberships_{column}",
            "workspace_memberships",
            [column],
        )

    op.create_table(
        "workspace_invitations",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("role", invitation_role, nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column(
            "status", invitation_status, nullable=False, server_default="pending"
        ),
        sa.Column("invited_by_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("email = lower(email)", name="email_normalized"),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["invited_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    for column in ("workspace_id", "email", "status"):
        op.create_index(
            f"ix_workspace_invitations_{column}",
            "workspace_invitations",
            [column],
        )
    op.create_index(
        "uq_workspace_invitations_pending_email",
        "workspace_invitations",
        ["workspace_id", "email"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )

    op.create_table(
        "audit_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True)),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True)),
        sa.Column("action", sa.String(150), nullable=False),
        sa.Column("resource_type", sa.String(100), nullable=False),
        sa.Column("resource_id", postgresql.UUID(as_uuid=True)),
        sa.Column("outcome", sa.String(30), nullable=False),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(),
            nullable=False,
            server_default="{}",
        ),
        sa.Column("request_id", sa.String(100)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"], ["workspaces.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "workspace_id",
        "actor_user_id",
        "action",
        "outcome",
        "request_id",
        "created_at",
    ):
        op.create_index(f"ix_audit_events_{column}", "audit_events", [column])

    for table in ("documents", "answer_requests", "conversations"):
        op.add_column(
            table,
            sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True)),
        )
        op.create_foreign_key(
            f"fk_{table}_created_by_user_id_users",
            table,
            "users",
            ["created_by_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        op.create_index(
            f"ix_{table}_created_by_user_id", table, ["created_by_user_id"]
        )

    op.add_column(
        "evaluation_runs",
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True)),
    )
    op.add_column(
        "evaluation_runs",
        sa.Column("created_by_user_id", postgresql.UUID(as_uuid=True)),
    )
    op.execute(
        """
        UPDATE evaluation_runs
        SET workspace_id =
            CASE
                WHEN configuration_json->>'workspace_id'
                    ~ '^[0-9a-fA-F-]{36}$'
                THEN (configuration_json->>'workspace_id')::uuid
                ELSE NULL
            END
        """
    )
    op.execute(
        """
        UPDATE evaluation_runs AS evaluation
        SET workspace_id = NULL
        WHERE workspace_id IS NOT NULL
          AND NOT EXISTS (
              SELECT 1
              FROM workspaces AS workspace
              WHERE workspace.id = evaluation.workspace_id
          )
        """
    )
    op.create_foreign_key(
        "fk_evaluation_runs_workspace_id_workspaces",
        "evaluation_runs",
        "workspaces",
        ["workspace_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_evaluation_runs_created_by_user_id_users",
        "evaluation_runs",
        "users",
        ["created_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_evaluation_runs_workspace_id", "evaluation_runs", ["workspace_id"]
    )
    op.create_index(
        "ix_evaluation_runs_created_by_user_id",
        "evaluation_runs",
        ["created_by_user_id"],
    )


def downgrade() -> None:
    for name in ("created_by_user_id", "workspace_id"):
        op.drop_index(f"ix_evaluation_runs_{name}", table_name="evaluation_runs")
        op.drop_constraint(
            f"fk_evaluation_runs_{name}_{'users' if name.startswith('created') else 'workspaces'}",
            "evaluation_runs",
            type_="foreignkey",
        )
        op.drop_column("evaluation_runs", name)
    for table in ("conversations", "answer_requests", "documents"):
        op.drop_index(f"ix_{table}_created_by_user_id", table_name=table)
        op.drop_constraint(
            f"fk_{table}_created_by_user_id_users", table, type_="foreignkey"
        )
        op.drop_column(table, "created_by_user_id")
    op.drop_table("audit_events")
    op.drop_table("workspace_invitations")
    op.drop_table("workspace_memberships")
    op.drop_table("users")
    bind = op.get_bind()
    for enum_type in (
        invitation_role,
        invitation_status,
        membership_status,
        workspace_role,
        user_status,
    ):
        enum_type.drop(bind, checkfirst=True)
