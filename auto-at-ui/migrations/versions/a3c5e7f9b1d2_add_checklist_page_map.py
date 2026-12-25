"""Store the page map of a checklist (what the scan of its target page found).

Revision ID: a3c5e7f9b1d2
Revises: c7d9e1f3a5b8
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a3c5e7f9b1d2"
down_revision = "c7d9e1f3a5b8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Nullable, no default, no index, no backfill: a catalog change that does not rewrite the
    # table. Checklists planned before the scan have no map.
    op.add_column(
        "checklists",
        sa.Column("page_map", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("checklists", "page_map")
