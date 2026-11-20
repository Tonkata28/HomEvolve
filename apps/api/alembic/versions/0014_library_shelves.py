"""library: the manager uploads to the protocols and finance shelves too; offers can be removed

Revision ID: 0014
Revises: 0013
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""ALTER TYPE "LibraryCategory" ADD VALUE IF NOT EXISTS 'PROTOCOLS'""")
    op.execute("""ALTER TYPE "LibraryCategory" ADD VALUE IF NOT EXISTS 'FINANCE'""")
    for table in ("offers", "offer_topics"):
        op.add_column(table, sa.Column("removed_at", postgresql.TIMESTAMP(precision=3)))


def downgrade() -> None:
    for table in ("offers", "offer_topics"):
        op.drop_column(table, "removed_at")
    # PostgreSQL cannot drop a value from an enum; rows using it would have to go first.
    op.execute("DELETE FROM library_items WHERE category IN ('PROTOCOLS', 'FINANCE')")
