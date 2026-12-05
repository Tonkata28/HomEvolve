"""push notifications: the devices that get them and which kinds each account wants

Only new tables; nothing that exists changes.

- push_subscriptions: one row per browser (Web Push endpoint and keys) or Android phone (Firebase
  token). A device belongs to one account at a time; signing out removes it.
- push_preferences: which kinds of notifications come as push, per account. No row = all on.

Revision ID: 0032
Revises: 0031
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "push_subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="push_subscriptions_user_id_fkey"),
            nullable=False,
        ),
        sa.Column("platform", sa.String(10), nullable=False),
        sa.Column("address", sa.String(), nullable=False),
        sa.Column("keys", postgresql.JSONB()),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(precision=3),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.Column("last_seen_at", postgresql.TIMESTAMP(precision=3)),
        sa.UniqueConstraint("address", name="push_subscriptions_address_key"),
    )
    op.create_index("ix_push_subscriptions_user_id", "push_subscriptions", ["user_id"])
    op.create_table(
        "push_preferences",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="push_preferences_user_id_fkey"),
            primary_key=True,
        ),
        sa.Column("settings", postgresql.JSONB(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("push_preferences")
    op.drop_index("ix_push_subscriptions_user_id", table_name="push_subscriptions")
    op.drop_table("push_subscriptions")
