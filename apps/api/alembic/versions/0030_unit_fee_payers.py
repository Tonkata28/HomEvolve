"""finance: who of the owner and the tenant pays each fee category of a rented unit

The condominium still charges the unit as a whole; this only says how the two share it under their
lease, so each of them sees "твоят дял". Only changes from the default are stored.

Revision ID: 0030
Revises: 0029
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None


PAYERS = ("OWNER", "TENANT")
CATEGORIES = ("CLEANING", "ELECTRICITY", "ELEVATOR", "MANAGEMENT", "MAINTENANCE", "REPAIR_FUND", "EXTRA")


def upgrade() -> None:
    postgresql.ENUM(*PAYERS, name="FeePayer").create(op.get_bind())
    op.create_table(
        "unit_fee_payers",
        sa.Column(
            "unit_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("units.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "category",
            postgresql.ENUM(*CATEGORIES, name="FeeCategory", create_type=False),
            primary_key=True,
        ),
        sa.Column("payer", postgresql.ENUM(*PAYERS, name="FeePayer", create_type=False), nullable=False),
        sa.Column(
            "updated_at",
            postgresql.TIMESTAMP(precision=3),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("unit_fee_payers")
    postgresql.ENUM(*PAYERS, name="FeePayer").drop(op.get_bind())
