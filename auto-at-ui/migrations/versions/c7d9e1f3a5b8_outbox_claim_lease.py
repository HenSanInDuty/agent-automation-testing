"""outbox claim and lease columns for the run dispatch queue

Revision ID: c7d9e1f3a5b8
Revises: e2a4c6d8f0b1
"""

import sqlalchemy as sa
from alembic import op

revision = "c7d9e1f3a5b8"
down_revision = "e2a4c6d8f0b1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "outbox_events",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
    )
    op.add_column(
        "outbox_events",
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column("outbox_events", sa.Column("claimed_by", sa.String(length=100), nullable=True))
    op.add_column(
        "outbox_events", sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "outbox_events", sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("outbox_events", sa.Column("last_error", sa.String(length=200), nullable=True))
    # outbox_events is small (2 485 rows measured 2026-12-19), so a plain CREATE INDEX is fine.
    op.create_index(
        "ix_outbox_events_dispatchable",
        "outbox_events",
        ["created_at"],
        postgresql_where=sa.text("published_at IS NULL AND event_type = 'test.run.requested.v1'"),
    )


def downgrade() -> None:
    op.drop_index("ix_outbox_events_dispatchable", table_name="outbox_events")
    op.drop_column("outbox_events", "last_error")
    op.drop_column("outbox_events", "next_attempt_at")
    op.drop_column("outbox_events", "lease_expires_at")
    op.drop_column("outbox_events", "claimed_by")
    op.drop_column("outbox_events", "attempts")
    op.drop_column("outbox_events", "created_at")
