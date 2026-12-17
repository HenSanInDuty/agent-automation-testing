"""Add the six tables of uploaded QA checklists.

Revision ID: d1f3a5c7e9b2
Revises: c8d0e2f4a6b8
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "d1f3a5c7e9b2"
down_revision = "c8d0e2f4a6b8"
branch_labels = None
depends_on = None


def _created_at() -> sa.Column:
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False)


def upgrade() -> None:
    op.create_table(
        "checklist_uploads",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("created_by", sa.String(length=200), nullable=False),
        _created_at(),
        sa.Column("tenant_id", sa.String(length=200), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_checklist_uploads_tenant_id"), "checklist_uploads", ["tenant_id"], unique=False
    )
    op.create_index(
        "ix_checklist_uploads_project_created",
        "checklist_uploads",
        ["tenant_id", "project_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "uq_checklist_uploads_live_sha256",
        "checklist_uploads",
        ["tenant_id", "project_id", "sha256"],
        unique=True,
        postgresql_where=sa.text("state <> 'deleted'"),
    )

    op.create_table(
        "checklists",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("upload_id", sa.Uuid(), nullable=False),
        sa.Column("sheet_name", sa.String(length=200), nullable=False),
        sa.Column("column_map", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("target_url", sa.Text(), nullable=False),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("plan_hash", sa.String(length=64), nullable=True),
        sa.Column("resolved_plan_hash", sa.String(length=64), nullable=True),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(length=200), nullable=False),
        _created_at(),
        sa.Column("tenant_id", sa.String(length=200), nullable=False),
        sa.ForeignKeyConstraint(["upload_id"], ["checklist_uploads.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("upload_id", "sheet_name", name="uq_checklists_sheet"),
    )
    op.create_index(op.f("ix_checklists_tenant_id"), "checklists", ["tenant_id"], unique=False)

    op.create_table(
        "checklist_rows",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("checklist_id", sa.Uuid(), nullable=False),
        sa.Column("row_no", sa.Integer(), nullable=False),
        sa.Column("page", sa.Text(), nullable=False),
        sa.Column("area", sa.Text(), nullable=False),
        sa.Column("item", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("orig_desktop", sa.Text(), nullable=False),
        sa.Column("orig_mobile", sa.Text(), nullable=False),
        sa.Column("plan", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("plan_source", sa.String(length=16), nullable=True),
        sa.Column("edited_by", sa.String(length=200), nullable=True),
        sa.Column("resolve", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("tenant_id", sa.String(length=200), nullable=False),
        sa.ForeignKeyConstraint(["checklist_id"], ["checklists.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("checklist_id", "row_no", name="uq_checklist_rows_no"),
    )
    op.create_index(
        op.f("ix_checklist_rows_tenant_id"), "checklist_rows", ["tenant_id"], unique=False
    )

    op.create_table(
        "checklist_analyses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("checklist_id", sa.Uuid(), nullable=False),
        sa.Column("batch_no", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column("prompt_version", sa.String(length=100), nullable=False),
        sa.Column("input_hash", sa.String(length=64), nullable=False),
        sa.Column("output", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("created_by", sa.String(length=200), nullable=False),
        _created_at(),
        sa.Column("tenant_id", sa.String(length=200), nullable=False),
        sa.ForeignKeyConstraint(["checklist_id"], ["checklists.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "checklist_id", "input_hash", "batch_no", name="uq_checklist_analyses_batch"
        ),
    )
    op.create_index(
        op.f("ix_checklist_analyses_tenant_id"), "checklist_analyses", ["tenant_id"], unique=False
    )

    op.create_table(
        "checklist_approvals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("checklist_id", sa.Uuid(), nullable=False),
        sa.Column("plan_hash", sa.String(length=64), nullable=False),
        sa.Column("approved", sa.Boolean(), nullable=False),
        sa.Column("decided_by", sa.String(length=200), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        _created_at(),
        sa.Column("tenant_id", sa.String(length=200), nullable=False),
        sa.ForeignKeyConstraint(["checklist_id"], ["checklists.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_checklist_approvals_checklist_id"),
        "checklist_approvals",
        ["checklist_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_checklist_approvals_tenant_id"), "checklist_approvals", ["tenant_id"], unique=False
    )
    op.create_index(
        "uq_checklist_approvals_approved_hash",
        "checklist_approvals",
        ["checklist_id", "plan_hash"],
        unique=True,
        postgresql_where=sa.text("approved"),
    )

    op.create_table(
        "checklist_results",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("checklist_id", sa.Uuid(), nullable=False),
        sa.Column("approval_id", sa.Uuid(), nullable=False),
        sa.Column("row_id", sa.Uuid(), nullable=False),
        sa.Column("viewport", sa.String(length=8), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=True),
        sa.Column("test_name", sa.String(length=100), nullable=True),
        sa.Column("session_id", sa.Uuid(), nullable=True),
        sa.Column("detail", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tenant_id", sa.String(length=200), nullable=False),
        sa.ForeignKeyConstraint(["approval_id"], ["checklist_approvals.id"]),
        sa.ForeignKeyConstraint(["checklist_id"], ["checklists.id"]),
        sa.ForeignKeyConstraint(["row_id"], ["checklist_rows.id"]),
        sa.ForeignKeyConstraint(["run_id"], ["test_runs.id"]),
        sa.ForeignKeyConstraint(["session_id"], ["visual_exploration_sessions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("approval_id", "row_id", "viewport", name="uq_checklist_results_cell"),
    )
    op.create_index(
        op.f("ix_checklist_results_checklist_id"),
        "checklist_results",
        ["checklist_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_checklist_results_tenant_id"), "checklist_results", ["tenant_id"], unique=False
    )


def downgrade() -> None:
    # Reverse foreign-key order; the files in RustFS under tenants/*/checklists/ are removed apart.
    op.drop_table("checklist_results")
    op.drop_table("checklist_approvals")
    op.drop_table("checklist_analyses")
    op.drop_table("checklist_rows")
    op.drop_table("checklists")
    op.drop_table("checklist_uploads")
