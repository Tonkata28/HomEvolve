"""meetings: integrated video room lifecycle

Revision ID: 0028
Revises: 0027
"""

import sqlalchemy as sa

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "meetings", sa.Column("internal_video", sa.Boolean(), server_default=sa.false(), nullable=False)
    )
    op.add_column("meetings", sa.Column("room_started_at", sa.DateTime(), nullable=True))
    op.add_column("meetings", sa.Column("room_ended_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("meetings", "room_ended_at")
    op.drop_column("meetings", "room_started_at")
    op.drop_column("meetings", "internal_video")
