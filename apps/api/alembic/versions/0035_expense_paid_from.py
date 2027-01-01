"""cash: an expense says where it was paid from — the cash box or the bank account

Until now every expense lowered the cash box, also one paid by bank transfer, so the box could show
less than nothing. Expenses recorded before this stay „в брой“, as they were entered.

Revision ID: 0035
Revises: 0034
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None

SOURCES = ("CASH", "ACCOUNT")


def upgrade() -> None:
    postgresql.ENUM(*SOURCES, name="PaidFrom").create(op.get_bind())
    op.add_column(
        "expenses",
        sa.Column(
            "paid_from",
            postgresql.ENUM(*SOURCES, name="PaidFrom", create_type=False),
            server_default="CASH",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("expenses", "paid_from")
    postgresql.ENUM(*SOURCES, name="PaidFrom").drop(op.get_bind())
