"""buildings: structure, people, roles and join requests

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TIMESTAMP = postgresql.TIMESTAMP(precision=3)
UUID = postgresql.UUID(as_uuid=True)


def _id() -> sa.Column:
    return sa.Column("id", UUID, primary_key=True)


def _created() -> sa.Column:
    return sa.Column("created_at", TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp())


def _fk(name: str, target: str, ondelete: str, nullable: bool = False) -> sa.Column:
    return sa.Column(name, UUID, sa.ForeignKey(target, ondelete=ondelete), nullable=nullable)


def upgrade() -> None:
    op.create_table(
        "buildings",
        _id(),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("address", sa.Text(), nullable=False),
        sa.Column("city", sa.Text(), nullable=False),
        sa.Column("photo_url", sa.Text()),
        sa.Column("management_mode", sa.Enum("TOGETHER", "SEPARATE", name="ManagementMode"), nullable=False),
        _fk("created_by_id", "users.id", "SET NULL", nullable=True),
        _created(),
    )

    op.create_table(
        "condominiums",
        _id(),
        _fk("building_id", "buildings.id", "CASCADE"),
        sa.Column(
            "status",
            sa.Enum("ACTIVE", "AWAITING_MANAGER", "DISPUTED", name="CondominiumStatus"),
            nullable=False,
        ),
        sa.Column("join_code", sa.Text(), nullable=False, unique=True),
        _created(),
    )
    op.create_index("ix_condominiums_building_id", "condominiums", ["building_id"])

    op.create_table(
        "entrances",
        _id(),
        _fk("building_id", "buildings.id", "CASCADE"),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        _fk("condominium_id", "condominiums.id", "RESTRICT"),
        sa.UniqueConstraint("building_id", "name"),
    )
    op.create_index("ix_entrances_condominium_id", "entrances", ["condominium_id"])

    op.create_table(
        "units",
        _id(),
        _fk("entrance_id", "entrances.id", "CASCADE"),
        sa.Column("number", sa.Text(), nullable=False),
        sa.Column("floor", sa.Integer(), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("entrance_id", "number"),
    )
    op.create_index("ix_units_entrance_id", "units", ["entrance_id"])

    op.create_table(
        "people",
        _id(),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL"), unique=True),
        sa.Column("full_name", sa.Text(), nullable=False),
        _created(),
    )

    op.create_table(
        "memberships",
        _id(),
        _fk("condominium_id", "condominiums.id", "CASCADE"),
        _fk("person_id", "people.id", "CASCADE"),
        sa.Column("role", sa.Enum("MANAGER", "CONTROLLER", "CASHIER", name="MemberRole"), nullable=False),
        sa.Column("started_at", TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("ended_at", TIMESTAMP),
    )
    op.create_index("ix_memberships_condominium_id", "memberships", ["condominium_id"])
    op.create_index("memberships_person_idx", "memberships", ["person_id"])

    for table in ("ownerships", "occupancies"):
        columns = [
            _id(),
            _fk("unit_id", "units.id", "CASCADE"),
            _fk("person_id", "people.id", "CASCADE"),
        ]
        if table == "occupancies":
            columns.append(
                sa.Column("kind", sa.Enum("TENANT", "RESIDENT", name="OccupancyKind"), nullable=False)
            )
        columns += [
            sa.Column("started_at", TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp()),
            sa.Column("ended_at", TIMESTAMP),
        ]
        op.create_table(table, *columns)
        op.create_index(f"ix_{table}_unit_id", table, ["unit_id"])
        op.create_index(f"{table}_person_idx", table, ["person_id"])

    op.create_table(
        "join_requests",
        _id(),
        _fk("user_id", "users.id", "CASCADE"),
        _fk("condominium_id", "condominiums.id", "CASCADE"),
        _fk("unit_id", "units.id", "CASCADE"),
        sa.Column("role", sa.Enum("OWNER", "TENANT", name="JoinRole"), nullable=False),
        sa.Column(
            "status",
            sa.Enum("PENDING", "APPROVED", "REJECTED", "CANCELLED", name="RequestStatus"),
            nullable=False,
        ),
        _fk("decided_by_id", "users.id", "SET NULL", nullable=True),
        sa.Column("decided_at", TIMESTAMP),
        _created(),
    )
    # One open request per person and unit.
    op.create_index(
        "join_requests_one_pending_idx",
        "join_requests",
        ["user_id", "unit_id"],
        unique=True,
        postgresql_where=sa.text("status = 'PENDING'"),
    )
    op.create_index("join_requests_condominium_status_idx", "join_requests", ["condominium_id", "status"])


def downgrade() -> None:
    for table in (
        "join_requests",
        "occupancies",
        "ownerships",
        "memberships",
        "people",
        "units",
        "entrances",
        "condominiums",
        "buildings",
    ):
        op.drop_table(table)
    for enum in (
        "RequestStatus",
        "JoinRole",
        "OccupancyKind",
        "MemberRole",
        "CondominiumStatus",
        "ManagementMode",
    ):
        op.execute(f'DROP TYPE "{enum}"')
