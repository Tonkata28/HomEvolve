"""access: the controller on each entrance and every unlock request

Revision ID: 0012
Revises: 0011
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None

TIMESTAMP = postgresql.TIMESTAMP(precision=3)
UUID = postgresql.UUID(as_uuid=True)


def _created():
    return sa.Column("created_at", TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp())


def upgrade() -> None:
    status = postgresql.ENUM("DENIED", "SENT", "EXECUTED", "FAILED", "EXPIRED", name="UnlockStatus")
    reason = postgresql.ENUM(
        "NOT_ALLOWED", "NO_DEVICE", "DEVICE_OFFLINE", "DEVICE_ERROR", "NO_ANSWER", name="UnlockReason"
    )
    for enum in (status, reason):
        enum.create(op.get_bind())
    status, reason = (postgresql.ENUM(name=e.name, create_type=False) for e in (status, reason))

    op.create_table(
        "access_devices",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("entrance_id", UUID, sa.ForeignKey("entrances.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        _created(),
        sa.Column("revoked_at", TIMESTAMP),
    )
    op.create_index(
        "access_devices_one_per_entrance_idx",
        "access_devices",
        ["entrance_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    op.create_table(
        "unlock_requests",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("client_id", UUID, nullable=False),
        sa.Column("entrance_id", UUID, sa.ForeignKey("entrances.id", ondelete="CASCADE"), nullable=False),
        sa.Column("device_id", UUID, sa.ForeignKey("access_devices.id", ondelete="SET NULL")),
        sa.Column("status", status, nullable=False),
        sa.Column("reason", reason),
        _created(),
        sa.Column("expires_at", TIMESTAMP),
        sa.Column("finished_at", TIMESTAMP),
        sa.UniqueConstraint("user_id", "client_id", name="unlock_requests_once_per_client_id"),
    )
    op.create_index("unlock_requests_entrance_created_idx", "unlock_requests", ["entrance_id", "created_at"])


def downgrade() -> None:
    op.drop_table("unlock_requests")
    op.drop_table("access_devices")
    op.execute('DROP TYPE "UnlockReason"')
    op.execute('DROP TYPE "UnlockStatus"')
