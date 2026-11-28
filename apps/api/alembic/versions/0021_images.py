"""images: profile photos of buildings and people, stored in the database (5 MB, JPEG/PNG)

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "images",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("content_type", sa.String(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column(
            "uploaded_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")
        ),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(precision=3),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )
    op.add_column("users", sa.Column("photo_id", postgresql.UUID(as_uuid=True)))
    op.add_column("buildings", sa.Column("photo_id", postgresql.UUID(as_uuid=True)))


def downgrade() -> None:
    op.drop_column("buildings", "photo_id")
    op.drop_column("users", "photo_id")
    op.drop_table("images")
