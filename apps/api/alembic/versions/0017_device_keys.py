"""access: each controller signs in with its own secret key; only its SHA-256 is stored

Revision ID: 0017
Revises: 0016
"""

import sqlalchemy as sa

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("access_devices", sa.Column("key_hash", sa.String()))


def downgrade() -> None:
    op.drop_column("access_devices", "key_hash")
