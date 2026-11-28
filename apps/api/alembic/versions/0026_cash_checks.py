"""cash: the controller's yearly check of the cash (ЗУЕС чл. 24, ал. 5)

One row per check: the cash counted, what the book says at that moment, the result and, when
something is wrong, the findings for the report to the general meeting. Rows are only added.

Revision ID: 0026
Revises: 0025
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "cash_checks",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "condominium_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("condominiums.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("checked_on", sa.Date(), nullable=False),
        sa.Column("counted_cents", sa.Integer(), nullable=False),
        sa.Column("book_cents", sa.Integer(), nullable=False),
        sa.Column("result", sa.String(), nullable=False),
        sa.Column("findings", sa.String()),
        sa.Column("author_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("author_name", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(precision=3),
            server_default=sa.func.current_timestamp(),
            nullable=False,
        ),
    )
    op.create_index("cash_checks_condominium_idx", "cash_checks", ["condominium_id"])
    op.execute(
        """
        CREATE FUNCTION cash_checks_are_append_only() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'cash_checks is append-only';
        END;
        $$ LANGUAGE plpgsql;
        CREATE TRIGGER cash_checks_append_only BEFORE UPDATE OR DELETE ON cash_checks
            FOR EACH ROW EXECUTE FUNCTION cash_checks_are_append_only();
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER cash_checks_append_only ON cash_checks; DROP FUNCTION cash_checks_are_append_only();"
    )
    op.drop_table("cash_checks")
