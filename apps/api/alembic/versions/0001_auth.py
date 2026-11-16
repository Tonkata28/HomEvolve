"""auth: users, sessions, email_tokens

The first version of the server (NestJS + Prisma) created these exact tables. If they are
already there, this migration only takes them over, so existing accounts are kept.

Revision ID: 0001
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TIMESTAMP = postgresql.TIMESTAMP(precision=3)


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("users"):
        op.execute("DROP TABLE IF EXISTS _prisma_migrations")  # Prisma's own bookkeeping, no longer used
        return

    token_type = postgresql.ENUM("VERIFY_EMAIL", "REGISTRATION_WAIT", "RESET_PASSWORD", name="EmailTokenType")

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("full_name", sa.Text(), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("email_verified_at", TIMESTAMP),
        sa.Column("terms_accepted_at", TIMESTAMP, nullable=False),
        sa.Column("created_at", TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("updated_at", TIMESTAMP, nullable=False),
    )
    op.create_index("users_email_key", "users", ["email"], unique=True)

    op.create_table(
        "sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE", onupdate="CASCADE"),
            nullable=False,
        ),
        sa.Column("refresh_token_hash", sa.Text(), nullable=False),
        sa.Column("user_agent", sa.Text()),
        sa.Column("expires_at", TIMESTAMP, nullable=False),
        sa.Column("revoked_at", TIMESTAMP),
        sa.Column("created_at", TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("last_used_at", TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp()),
    )
    op.create_index("sessions_user_id_idx", "sessions", ["user_id"])

    op.create_table(
        "email_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE", onupdate="CASCADE"),
            nullable=False,
        ),
        sa.Column("type", token_type, nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", TIMESTAMP, nullable=False),
        sa.Column("used_at", TIMESTAMP),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp()),
    )
    op.create_index("email_tokens_user_id_type_idx", "email_tokens", ["user_id", "type"])
    op.create_index("email_tokens_token_hash_idx", "email_tokens", ["token_hash"])


def downgrade() -> None:
    op.drop_table("email_tokens")
    op.drop_table("sessions")
    op.drop_table("users")
    op.execute('DROP TYPE "EmailTokenType"')
