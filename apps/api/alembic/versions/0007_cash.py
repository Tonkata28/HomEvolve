"""cash book: receipts, documents, expenses, controller decisions, disputes and reversals

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

TIMESTAMP = postgresql.TIMESTAMP(precision=3)
UUID = postgresql.UUID(as_uuid=True)
CATEGORY = postgresql.ENUM(name="FeeCategory", create_type=False)
APPEND_ONLY = ("cash_receipts", "documents", "expenses", "expense_decisions", "expense_disputes", "reversals")


def _ref(table, nullable=False, unique=False, ondelete="RESTRICT"):
    return sa.Column(
        f"{table.rstrip('s')}_id" if table != "condominiums" else "condominium_id",
        UUID,
        sa.ForeignKey(f"{table}.id", ondelete=ondelete),
        nullable=nullable,
        unique=unique,
    )


def _user(name):
    return sa.Column(name, UUID, sa.ForeignKey("users.id", ondelete="SET NULL"))


def _created():
    return sa.Column("created_at", TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp())


def upgrade() -> None:
    # Receipt numbers are counted per condominium; the row is locked while a number is taken.
    op.add_column(
        "condominiums", sa.Column("last_receipt_number", sa.Integer(), nullable=False, server_default="0")
    )
    # A cancelled cash receipt writes REVERSAL rows into the journal.
    op.execute("ALTER TYPE \"JournalKind\" ADD VALUE IF NOT EXISTS 'REVERSAL'")

    op.create_table(
        "cash_receipts",
        sa.Column("id", UUID, primary_key=True),
        _ref("condominiums"),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column(
            "payment_id", UUID, sa.ForeignKey("payments.id", ondelete="RESTRICT"), nullable=False, unique=True
        ),
        sa.Column("unit_id", UUID, sa.ForeignKey("units.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("payer_name", sa.Text(), nullable=False),
        _user("received_by_id"),
        sa.Column("received_by_name", sa.Text(), nullable=False),
        _created(),
        sa.UniqueConstraint("condominium_id", "number"),
    )
    op.create_table(
        "documents",
        sa.Column("id", UUID, primary_key=True),
        _ref("condominiums"),
        sa.Column("sha256", sa.Text(), nullable=False, index=True),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        _user("uploaded_by_id"),
        _created(),
    )
    op.create_table(
        "expenses",
        sa.Column("id", UUID, primary_key=True),
        _ref("condominiums"),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("spent_on", sa.Date(), nullable=False),
        sa.Column("category", CATEGORY, nullable=False),
        sa.Column("supplier", sa.Text(), nullable=False),
        sa.Column("eik", sa.Text()),
        sa.Column("document_no", sa.Text()),
        sa.Column("document_id", UUID, sa.ForeignKey("documents.id", ondelete="RESTRICT")),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("no_document", sa.Boolean(), nullable=False),
        sa.Column("no_document_reason", sa.Text()),
        sa.Column("craftsman_phone", sa.Text()),
        sa.Column("needs_controller", sa.Boolean(), nullable=False),
        sa.Column("assembly_decision", sa.Text()),
        _user("created_by_id"),
        sa.Column("created_by_name", sa.Text(), nullable=False),
        _created(),
        sa.CheckConstraint("amount_cents > 0", name="expenses_amount_positive"),
        # Either a document, or the reason why there is none.
        sa.CheckConstraint(
            "(no_document AND no_document_reason IS NOT NULL)"
            " OR (NOT no_document AND document_id IS NOT NULL)",
            name="expenses_document_or_reason",
        ),
    )
    op.create_index("expenses_condominium_idx", "expenses", ["condominium_id", "spent_on"])
    op.create_table(
        "expense_decisions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "expense_id", UUID, sa.ForeignKey("expenses.id", ondelete="RESTRICT"), nullable=False, unique=True
        ),
        sa.Column("approved", sa.Boolean(), nullable=False),
        _user("decided_by_id"),
        sa.Column("decided_by_name", sa.Text(), nullable=False),
        _created(),
    )
    op.create_table(
        "expense_disputes",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "expense_id", UUID, sa.ForeignKey("expenses.id", ondelete="RESTRICT"), nullable=False, index=True
        ),
        _user("user_id"),
        sa.Column("author_name", sa.Text(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        _created(),
    )
    op.create_table(
        "reversals",
        sa.Column("id", UUID, primary_key=True),
        _ref("condominiums"),
        sa.Column("receipt_id", UUID, sa.ForeignKey("cash_receipts.id", ondelete="RESTRICT"), unique=True),
        sa.Column("expense_id", UUID, sa.ForeignKey("expenses.id", ondelete="RESTRICT"), unique=True),
        sa.Column("reason", sa.Text(), nullable=False),
        _user("created_by_id"),
        sa.Column("created_by_name", sa.Text(), nullable=False),
        _created(),
        sa.CheckConstraint("(receipt_id IS NULL) <> (expense_id IS NULL)", name="reversals_one_target"),
    )

    # AT17: these tables only grow. The only change allowed is the database itself clearing
    # a user reference when that account is deleted (ON DELETE SET NULL); names stay as text.
    op.execute(
        """
        CREATE FUNCTION cash_is_append_only() RETURNS trigger AS $$
        DECLARE
            people text[] := ARRAY[
                'user_id', 'received_by_id', 'uploaded_by_id', 'created_by_id', 'decided_by_id'
            ];
        BEGIN
            IF TG_OP = 'DELETE' OR (to_jsonb(NEW) - people) <> (to_jsonb(OLD) - people) THEN
                RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    for table in APPEND_ONLY:
        op.execute(
            f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION cash_is_append_only()"
        )


def downgrade() -> None:
    for table in APPEND_ONLY:
        op.execute(f"DROP TRIGGER {table}_append_only ON {table}")
    op.execute("DROP FUNCTION cash_is_append_only()")
    for table in (
        "reversals",
        "expense_disputes",
        "expense_decisions",
        "expenses",
        "documents",
        "cash_receipts",
    ):
        op.drop_table(table)
    op.drop_column("condominiums", "last_receipt_number")
    # PostgreSQL cannot remove a value from an enum; REVERSAL stays in "JournalKind".
