"""access: optionally restrict one controller to one user

Revision ID: 0027
Revises: 0026
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "access_devices", sa.Column("allowed_user_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.create_foreign_key(
        "access_devices_allowed_user_id_fkey",
        "access_devices",
        "users",
        ["allowed_user_id"],
        ["id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint("access_devices_allowed_user_id_fkey", "access_devices", type_="foreignkey")
    op.drop_column("access_devices", "allowed_user_id")
