"""Store the approved plan with each checklist approval.

Revision ID: e2a4c6d8f0b1
Revises: d1f3a5c7e9b2
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e2a4c6d8f0b1"
down_revision = "d1f3a5c7e9b2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Nullable, no backfill: rejections and approvals made before this column have none.
    op.add_column(
        "checklist_approvals",
        sa.Column("plan_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("checklist_approvals", "plan_snapshot")
