"""buildings: support contacts (lift, doors, emergencies) entered by the manager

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

CATEGORY = postgresql.ENUM("LIFT", "DOORS", "EMERGENCY", "OTHER", name="SupportCategory", create_type=False)


def upgrade() -> None:
    CATEGORY.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "support_contacts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "building_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("buildings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("category", CATEGORY, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("note", sa.String(), nullable=False, server_default=""),
        sa.Column("phone", sa.String()),
        sa.Column(
            "created_by_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")
        ),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(precision=3),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
    )
    op.create_index("ix_support_contacts_building_id", "support_contacts", ["building_id"])


def downgrade() -> None:
    op.drop_table("support_contacts")
    CATEGORY.drop(op.get_bind(), checkfirst=True)
