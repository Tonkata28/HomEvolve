"""finance: fees split by the people who live there, a plan per unit, and the decision behind a rule

- FeeBasis PER_PERSON (ЗУЕС чл. 51, ал. 1) and CUSTOM (amounts the general meeting set per unit);
- fee_rules.decision: which decision of the general meeting the manager is entering (чл. 11, т. 5);
- fee_rule_amounts: the amount of each unit for a CUSTOM rule.

Revision ID: 0025
Revises: 0024
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A new value in a PostgreSQL enum cannot be added inside a transaction block.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE \"FeeBasis\" ADD VALUE IF NOT EXISTS 'PER_PERSON'")
        op.execute("ALTER TYPE \"FeeBasis\" ADD VALUE IF NOT EXISTS 'CUSTOM'")
    op.add_column("fee_rules", sa.Column("decision", sa.String()))
    op.create_table(
        "fee_rule_amounts",
        sa.Column(
            "fee_rule_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("fee_rules.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "unit_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("units.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.CheckConstraint("amount_cents >= 0", name="fee_rule_amounts_not_negative"),
    )


def downgrade() -> None:
    # PostgreSQL cannot drop a value from an enum; rules that use it would have to go first.
    op.drop_table("fee_rule_amounts")
    op.drop_column("fee_rules", "decision")
