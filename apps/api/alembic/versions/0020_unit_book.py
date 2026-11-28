"""buildings: unit purpose, area and ideal parts (ЗУЕС чл. 7, ал. 2, т. 1-2); fees by ideal parts

Revision ID: 0020
Revises: 0019
"""

import sqlalchemy as sa

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("units", sa.Column("purpose", sa.String()))
    op.add_column("units", sa.Column("area_m2", sa.Numeric(8, 2)))
    op.add_column("units", sa.Column("ideal_parts", sa.Numeric(7, 3)))
    # A new value in a PostgreSQL enum cannot be added inside a transaction block.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE \"FeeBasis\" ADD VALUE IF NOT EXISTS 'BY_IDEAL_PARTS'")


def downgrade() -> None:
    # PostgreSQL cannot drop a value from an enum; rules that use it would have to go first.
    op.drop_column("units", "ideal_parts")
    op.drop_column("units", "area_m2")
    op.drop_column("units", "purpose")
