"""user language: app and e-mail language per person ("bg" or "en")

Revision ID: 0022
Revises: 0021
"""

import sqlalchemy as sa

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("language", sa.String(2), nullable=False, server_default="bg"))


def downgrade() -> None:
    op.drop_column("users", "language")
