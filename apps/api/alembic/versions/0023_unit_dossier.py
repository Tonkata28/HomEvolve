"""buildings: the rest of the house book for one unit (ЗУЕС чл. 7, ал. 2, т. 4-7 и ал. 6)

- people.birth_month: month and year of birth, so children under 6 are not charged (чл. 51, ал. 2);
- ownerships.lives_here: an owner who rents the flat out is not counted as living there;
- units.usage and usage_multiplier: lived in, empty, up to 30 days a year, or business use (чл. 51);
- units.agreements: what the owner and the user agreed about the common parts (т. 7);
- unit_animals: animals that are walked outside, the passport number only if given (ал. 6);
- absences: months in which a person does not use the unit (т. 5).

Revision ID: 0023
Revises: 0022
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None


def _created_at() -> sa.Column:
    return sa.Column(
        "created_at",
        postgresql.TIMESTAMP(precision=3),
        server_default=sa.func.current_timestamp(),
        nullable=False,
    )


def upgrade() -> None:
    op.add_column("people", sa.Column("birth_month", sa.Date()))
    op.add_column(
        "ownerships", sa.Column("lives_here", sa.Boolean(), server_default=sa.true(), nullable=False)
    )
    op.add_column("units", sa.Column("usage", sa.String(), server_default="LIVED_IN", nullable=False))
    op.add_column("units", sa.Column("usage_multiplier", sa.Numeric(3, 1)))
    op.add_column("units", sa.Column("agreements", sa.String()))
    op.create_table(
        "unit_animals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "unit_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("units.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("name", sa.String()),
        sa.Column("passport", sa.String()),
        _created_at(),
        sa.Column("ended_at", postgresql.TIMESTAMP(precision=3)),
    )
    op.create_index("unit_animals_unit_idx", "unit_animals", ["unit_id"])
    op.create_table(
        "absences",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "unit_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("units.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "person_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("people.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("from_month", sa.Date(), nullable=False),
        sa.Column("to_month", sa.Date(), nullable=False),
        _created_at(),
        sa.CheckConstraint("to_month >= from_month", name="absences_order"),
    )
    op.create_index("absences_unit_idx", "absences", ["unit_id"])


def downgrade() -> None:
    op.drop_table("absences")
    op.drop_table("unit_animals")
    op.drop_column("units", "agreements")
    op.drop_column("units", "usage_multiplier")
    op.drop_column("units", "usage")
    op.drop_column("ownerships", "lives_here")
    op.drop_column("people", "birth_month")
