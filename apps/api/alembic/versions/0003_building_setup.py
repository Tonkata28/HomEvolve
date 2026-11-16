"""building setup: postal code, bank accounts, manager invites

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

TIMESTAMP = postgresql.TIMESTAMP(precision=3)
UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.add_column("buildings", sa.Column("postal_code", sa.Text()))

    op.create_table(
        "bank_accounts",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "condominium_id", UUID, sa.ForeignKey("condominiums.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("holder", sa.Text(), nullable=False),
        sa.Column("iban", sa.Text(), nullable=False),
        sa.Column("bank_name", sa.Text(), nullable=False),
        sa.Column("created_at", TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("ended_at", TIMESTAMP),
    )
    op.create_index("ix_bank_accounts_condominium_id", "bank_accounts", ["condominium_id"])

    op.create_table(
        "manager_invites",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "condominium_id", UUID, sa.ForeignKey("condominiums.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("token_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("created_by_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("expires_at", TIMESTAMP, nullable=False),
        sa.Column("used_at", TIMESTAMP),
        sa.Column("used_by_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp()),
    )
    op.create_index("ix_manager_invites_condominium_id", "manager_invites", ["condominium_id"])


def downgrade() -> None:
    op.drop_table("manager_invites")
    op.drop_table("bank_accounts")
    op.drop_column("buildings", "postal_code")
