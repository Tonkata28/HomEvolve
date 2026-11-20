"""cash: the opening balance, the cash a building had before it started using the app

Revision ID: 0018
Revises: 0017
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "cash_opening_balances",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "condominium_id",
            UUID,
            sa.ForeignKey("condominiums.id", ondelete="RESTRICT"),
            nullable=False,
            index=True,
        ),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("fund", sa.Text(), nullable=False),
        sa.Column("note", sa.Text()),
        sa.Column("created_by_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_by_name", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(precision=3),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.CheckConstraint("amount_cents > 0", name="cash_opening_balances_positive"),
        sa.CheckConstraint("fund IN ('MAINTENANCE', 'REPAIR')", name="cash_opening_balances_fund"),
    )
    # Append-only like the rest of the cash book (the function comes from 0007).
    op.execute(
        "CREATE TRIGGER cash_opening_balances_append_only BEFORE UPDATE OR DELETE ON cash_opening_balances "
        "FOR EACH ROW EXECUTE FUNCTION cash_is_append_only()"
    )
    # A reversal now cancels a receipt, an expense or an opening balance: exactly one of them.
    # The trigger on reversals allows no UPDATE, but adding a column with no default is no update.
    op.add_column(
        "reversals",
        sa.Column(
            "opening_balance_id",
            UUID,
            sa.ForeignKey("cash_opening_balances.id", ondelete="RESTRICT"),
            unique=True,
        ),
    )
    op.drop_constraint("reversals_one_target", "reversals", type_="check")
    op.create_check_constraint(
        "reversals_one_target",
        "reversals",
        "num_nonnulls(receipt_id, expense_id, opening_balance_id) = 1",
    )


def downgrade() -> None:
    op.drop_constraint("reversals_one_target", "reversals", type_="check")
    op.create_check_constraint(
        "reversals_one_target", "reversals", "(receipt_id IS NULL) <> (expense_id IS NULL)"
    )
    op.drop_column("reversals", "opening_balance_id")
    op.execute("DROP TRIGGER cash_opening_balances_append_only ON cash_opening_balances")
    op.drop_table("cash_opening_balances")
