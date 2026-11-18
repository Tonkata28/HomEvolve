"""community: signals with history, confirmations and withdrawal requests; polls

Revision ID: 0009
Revises: 0008
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None

TIMESTAMP = postgresql.TIMESTAMP(precision=3)
UUID = postgresql.UUID(as_uuid=True)


def _id():
    return sa.Column("id", UUID, primary_key=True)


def _created(name="created_at"):
    return sa.Column(name, TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp())


def _fk(name, table, ondelete="CASCADE", nullable=False, index=False):
    return sa.Column(
        name, UUID, sa.ForeignKey(f"{table}.id", ondelete=ondelete), nullable=nullable, index=index
    )


def upgrade() -> None:
    status = postgresql.ENUM("NEW", "IN_PROGRESS", "RESOLVED", "WITHDRAWN", name="IssueStatus")
    event = postgresql.ENUM(
        "CREATED",
        "STATUS",
        "NOTE",
        "WITHDRAWAL_REQUESTED",
        "WITHDRAWAL_APPROVED",
        "WITHDRAWAL_REJECTED",
        name="IssueEventKind",
    )
    withdrawal = postgresql.ENUM("PENDING", "APPROVED", "REJECTED", name="WithdrawalStatus")
    for enum in (status, event, withdrawal):
        enum.create(op.get_bind())
    status, event, withdrawal = (
        postgresql.ENUM(name=e.name, create_type=False) for e in (status, event, withdrawal)
    )

    op.create_table(
        "issues",
        _id(),
        _fk("building_id", "buildings"),
        _fk("entrance_id", "entrances", "SET NULL", nullable=True),
        sa.Column("floor", sa.Integer()),
        _fk("author_id", "users", "SET NULL", nullable=True),
        sa.Column("author_name", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        _fk("photo_id", "chat_attachments", "SET NULL", nullable=True),
        sa.Column("status", status, nullable=False),
        sa.Column("last_update", sa.Text()),
        _created(),
        _created("updated_at"),
        sa.Column("closed_at", TIMESTAMP),
    )
    op.create_index("issues_building_idx", "issues", ["building_id", "status"])
    op.create_table(
        "issue_events",
        _id(),
        _fk("issue_id", "issues", index=True),
        sa.Column("kind", event, nullable=False),
        sa.Column("status", status),
        sa.Column("text", sa.Text()),
        _fk("user_id", "users", "SET NULL", nullable=True),
        sa.Column("user_name", sa.Text(), nullable=False),
        _created(),
    )
    op.create_table(
        "issue_confirmations",
        _id(),
        _fk("issue_id", "issues"),
        _fk("user_id", "users"),
        _created(),
        sa.UniqueConstraint("issue_id", "user_id"),
    )
    op.create_table(
        "issue_withdrawals",
        _id(),
        _fk("issue_id", "issues", index=True),
        _fk("requester_id", "users", "SET NULL", nullable=True),
        sa.Column("requester_name", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", withdrawal, nullable=False),
        _created(),
        sa.Column("reviewed_at", TIMESTAMP),
        _fk("reviewer_id", "users", "SET NULL", nullable=True),
        sa.CheckConstraint("length(btrim(reason)) >= 10", name="issue_withdrawals_reason_length"),
    )
    op.create_index(
        "issue_withdrawals_one_pending",
        "issue_withdrawals",
        ["issue_id"],
        unique=True,
        postgresql_where=sa.text("status = 'PENDING'"),
    )
    op.create_table(
        "polls",
        _id(),
        _fk("condominium_id", "condominiums", index=True),
        _fk("building_id", "buildings"),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("closes_at", TIMESTAMP, nullable=False),
        sa.Column("closed_at", TIMESTAMP),
        _fk("created_by_id", "users", "SET NULL", nullable=True),
        sa.Column("created_by_name", sa.Text(), nullable=False),
        _created(),
    )
    op.create_table(
        "poll_options",
        _id(),
        _fk("poll_id", "polls", index=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
    )
    op.create_table(
        "poll_votes",
        _id(),
        _fk("poll_id", "polls", index=True),
        _fk("unit_id", "units"),
        _fk("option_id", "poll_options"),
        _fk("user_id", "users", "SET NULL", nullable=True),
        _created(),
        sa.UniqueConstraint("poll_id", "unit_id"),
    )


def downgrade() -> None:
    for table in (
        "poll_votes",
        "poll_options",
        "polls",
        "issue_withdrawals",
        "issue_confirmations",
        "issue_events",
        "issues",
    ):
        op.drop_table(table)
    for name in ("WithdrawalStatus", "IssueEventKind", "IssueStatus"):
        op.execute(f'DROP TYPE "{name}"')
