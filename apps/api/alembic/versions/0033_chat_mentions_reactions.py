"""chat: tag neighbours with @ and react to a message

Only added, empty for the messages that already exist.

- messages.mention_ids: the people tagged in the text („@Мария Иванова“). Worked out by the server
  from the text and the conversation's members when the message is sent or edited.
- messages.mentions_all: „@всички“ from the management of the building chat tags everyone in it.
- message_reactions: one emoji per person per message, from a short fixed list. Choosing another
  replaces it; choosing the same one again takes it back.

Revision ID: 0033
Revises: 0032
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column(
            "mention_ids",
            postgresql.ARRAY(postgresql.UUID(as_uuid=True)),
            nullable=False,
            server_default=sa.text("'{}'::uuid[]"),
        ),
    )
    op.add_column(
        "messages",
        sa.Column("mentions_all", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "message_reactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("messages.id", ondelete="CASCADE", name="message_reactions_message_id_fkey"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="message_reactions_user_id_fkey"),
            nullable=False,
        ),
        sa.Column("emoji", sa.String(16), nullable=False),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(precision=3),
            nullable=False,
            server_default=sa.func.current_timestamp(),
        ),
        sa.UniqueConstraint("message_id", "user_id", name="message_reactions_one_per_person"),
    )
    op.create_index("ix_message_reactions_message_id", "message_reactions", ["message_id"])


def downgrade() -> None:
    op.drop_index("ix_message_reactions_message_id", table_name="message_reactions")
    op.drop_table("message_reactions")
    op.drop_column("messages", "mentions_all")
    op.drop_column("messages", "mention_ids")
