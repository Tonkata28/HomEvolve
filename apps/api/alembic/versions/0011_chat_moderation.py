"""chat moderation: the management can hide a message in the building chat

Revision ID: 0011
Revises: 0010
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("hidden_at", postgresql.TIMESTAMP(precision=3)))
    op.add_column(
        "messages",
        sa.Column(
            "hidden_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")
        ),
    )


def downgrade() -> None:
    op.drop_column("messages", "hidden_by_id")
    op.drop_column("messages", "hidden_at")
