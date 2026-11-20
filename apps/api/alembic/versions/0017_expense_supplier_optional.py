"""cash: the craftsman's name is optional for an expense without a document

Revision ID: 0017
Revises: 0016
"""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Only the column's rule changes; the rows stay as they are (the table is append-only).
    op.alter_column("expenses", "supplier", nullable=True)


def downgrade() -> None:
    # Cannot be undone once an expense was saved without a name; the cash book is never rewritten.
    raise RuntimeError("expenses.supplier cannot be made required again without changing history")
