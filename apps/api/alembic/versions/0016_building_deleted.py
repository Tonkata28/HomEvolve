"""buildings: a manager can delete (close) a building; its history stays

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("buildings", sa.Column("deleted_at", postgresql.TIMESTAMP(precision=3)))
    op.add_column(
        "buildings",
        sa.Column(
            "deleted_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")
        ),
    )


def downgrade() -> None:
    op.drop_column("buildings", "deleted_by_id")
    op.drop_column("buildings", "deleted_at")
