"""meetings: general meetings, agenda, attendance intentions and protocols

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None

TIMESTAMP = postgresql.TIMESTAMP(precision=3)
UUID = postgresql.UUID(as_uuid=True)


def _fk(name, table, ondelete="CASCADE", nullable=False, index=False, unique=False):
    return sa.Column(
        name,
        UUID,
        sa.ForeignKey(f"{table}.id", ondelete=ondelete),
        nullable=nullable,
        index=index,
        unique=unique,
    )


def _created(name="created_at"):
    return sa.Column(name, TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp())


def upgrade() -> None:
    kind = postgresql.ENUM("GENERAL", "EXTRAORDINARY", "DISCUSSION", name="MeetingKind")
    fmt = postgresql.ENUM("IN_PERSON", "ONLINE", "HYBRID", name="MeetingFormat")
    status = postgresql.ENUM("DRAFT", "PUBLISHED", name="ProtocolStatus")
    for enum in (kind, fmt, status):
        enum.create(op.get_bind())
    kind, fmt, status = (postgresql.ENUM(name=e.name, create_type=False) for e in (kind, fmt, status))

    op.create_table(
        "meetings",
        sa.Column("id", UUID, primary_key=True),
        _fk("condominium_id", "condominiums", index=True),
        _fk("building_id", "buildings"),
        sa.Column("kind", kind, nullable=False),
        sa.Column("starts_at", TIMESTAMP, nullable=False),
        sa.Column("place", sa.Text(), nullable=False),
        sa.Column("format", fmt, nullable=False),
        sa.Column("online_url", sa.Text()),
        sa.Column("chair", sa.Text()),
        sa.Column("secretary", sa.Text()),
        _fk("created_by_id", "users", "SET NULL", nullable=True),
        sa.Column("created_by_name", sa.Text(), nullable=False),
        _created(),
        sa.Column("cancelled_at", TIMESTAMP),
    )
    op.create_table(
        "agenda_items",
        sa.Column("id", UUID, primary_key=True),
        _fk("meeting_id", "meetings", index=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
    )
    op.create_table(
        "attendance_intentions",
        sa.Column("id", UUID, primary_key=True),
        _fk("meeting_id", "meetings"),
        _fk("user_id", "users"),
        sa.Column("going", sa.Boolean(), nullable=False),
        _created(),
        sa.UniqueConstraint("meeting_id", "user_id"),
    )
    op.create_table(
        "protocols",
        sa.Column("id", UUID, primary_key=True),
        _fk("meeting_id", "meetings", unique=True),
        sa.Column("status", status, nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("answers", postgresql.JSONB(), nullable=False),
        _fk("author_id", "users", "SET NULL", nullable=True),
        sa.Column("author_name", sa.Text(), nullable=False),
        _created("updated_at"),
        sa.Column("published_at", TIMESTAMP),
    )


def downgrade() -> None:
    for table in ("protocols", "attendance_intentions", "agenda_items", "meetings"):
        op.drop_table(table)
    for name in ("ProtocolStatus", "MeetingFormat", "MeetingKind"):
        op.execute(f'DROP TYPE "{name}"')
