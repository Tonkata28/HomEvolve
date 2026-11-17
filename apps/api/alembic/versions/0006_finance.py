"""finance: fee rules, monthly charges, payments and the journal

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

TIMESTAMP = postgresql.TIMESTAMP(precision=3)
UUID = postgresql.UUID(as_uuid=True)
CATEGORIES = ("CLEANING", "ELECTRICITY", "ELEVATOR", "MANAGEMENT", "MAINTENANCE", "REPAIR_FUND", "EXTRA")


def _id():
    return sa.Column("id", UUID, primary_key=True)


def _created():
    return sa.Column("created_at", TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp())


def upgrade() -> None:
    category = postgresql.ENUM(*CATEGORIES, name="FeeCategory")
    basis = postgresql.ENUM("PER_UNIT", "SPLIT_EQUALLY", name="FeeBasis")
    status = postgresql.ENUM("CREATED", "CONFIRMED", "FAILED", name="PaymentStatus")
    kind = postgresql.ENUM("CHARGE", "PAYMENT", name="JournalKind")
    for enum in (category, basis, status, kind):
        enum.create(op.get_bind())
    category, basis, status, kind = (
        postgresql.ENUM(name=e.name, create_type=False) for e in (category, basis, status, kind)
    )

    def condo():
        return sa.ForeignKey("condominiums.id", ondelete="CASCADE")

    op.create_table(
        "fee_rules",
        _id(),
        sa.Column("condominium_id", UUID, condo(), nullable=False, index=True),
        sa.Column("category", category, nullable=False),
        sa.Column("basis", basis, nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("due_day", sa.Integer(), nullable=False),
        sa.Column("starts", sa.Date(), nullable=False),
        sa.Column("ends", sa.Date()),
        sa.Column("created_by_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        _created(),
        sa.CheckConstraint("amount_cents > 0", name="fee_rules_amount_positive"),
        sa.CheckConstraint("due_day BETWEEN 1 AND 28", name="fee_rules_due_day"),
    )
    op.create_table(
        "charges",
        _id(),
        sa.Column("condominium_id", UUID, condo(), nullable=False, index=True),
        sa.Column("unit_id", UUID, sa.ForeignKey("units.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("fee_rule_id", UUID, sa.ForeignKey("fee_rules.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("category", category, nullable=False),
        sa.Column("period", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        _created(),
        sa.UniqueConstraint("unit_id", "fee_rule_id", "period", name="charges_once_per_month"),
        sa.CheckConstraint("amount_cents >= 0", name="charges_amount_not_negative"),
    )
    op.create_table(
        "payments",
        _id(),
        sa.Column(
            "unit_id", UUID, sa.ForeignKey("units.id", ondelete="RESTRICT"), nullable=False, index=True
        ),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("status", status, nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("provider_ref", sa.Text(), unique=True),
        _created(),
        sa.Column("confirmed_at", TIMESTAMP),
        sa.CheckConstraint("amount_cents > 0", name="payments_amount_positive"),
    )
    op.create_table(
        "payment_allocations",
        _id(),
        sa.Column(
            "payment_id", UUID, sa.ForeignKey("payments.id", ondelete="CASCADE"), nullable=False, index=True
        ),
        sa.Column(
            "charge_id", UUID, sa.ForeignKey("charges.id", ondelete="RESTRICT"), nullable=False, index=True
        ),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.UniqueConstraint("payment_id", "charge_id"),
    )
    op.create_table(
        "journal_entries",
        _id(),
        sa.Column(
            "condominium_id", UUID, sa.ForeignKey("condominiums.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("unit_id", UUID, sa.ForeignKey("units.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("kind", kind, nullable=False),
        sa.Column("category", category, nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("charge_id", UUID, sa.ForeignKey("charges.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payment_id", UUID, sa.ForeignKey("payments.id", ondelete="RESTRICT")),
        _created(),
    )
    op.create_index("journal_condominium_idx", "journal_entries", ["condominium_id", "created_at"])
    op.create_index(
        "journal_payment_once_idx",
        "journal_entries",
        ["payment_id", "charge_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'PAYMENT'"),
    )
    op.create_index(
        "journal_charge_once_idx",
        "journal_entries",
        ["charge_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'CHARGE'"),
    )
    # FIN05 / AT17: the journal only grows. A trigger refuses UPDATE and DELETE, whoever asks.
    op.execute(
        """
        CREATE FUNCTION journal_is_append_only() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'journal_entries is append-only';
        END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER journal_append_only BEFORE UPDATE OR DELETE ON journal_entries
            FOR EACH ROW EXECUTE FUNCTION journal_is_append_only();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER journal_append_only ON journal_entries; DROP FUNCTION journal_is_append_only();")
    for table in ("journal_entries", "payment_allocations", "payments", "charges", "fee_rules"):
        op.drop_table(table)
    for name in ("JournalKind", "PaymentStatus", "FeeBasis", "FeeCategory"):
        op.execute(f'DROP TYPE "{name}"')
