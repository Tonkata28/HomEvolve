"""The phone is a plain contact: no SMS confirmation, so phone_verified_at goes away.

Pending phone changes from 0004 are deleted; they can never be confirmed now.
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("DELETE FROM profile_changes WHERE kind = 'phone'")
    op.drop_column("users", "phone_verified_at")


def downgrade():
    op.add_column("users", sa.Column("phone_verified_at", pg.TIMESTAMP(precision=3), nullable=True))
