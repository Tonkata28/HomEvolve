"""chat: edit a message, answer a message, pin one message per conversation

All three are only added, empty for the messages that already exist.

- messages.edited_at: the author changed the text (shown as „редактирано“)
- messages.reply_to_id: the message this one answers (a quote above it); a removed original leaves it empty
- conversations.pinned_message_id: the one message pinned under the header. In the building chat
  only the management pins; in a group or a direct chat any member does (app/chat/service.py).

Revision ID: 0031
Revises: 0030
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("edited_at", postgresql.TIMESTAMP(precision=3)))
    op.add_column(
        "messages",
        sa.Column(
            "reply_to_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("messages.id", ondelete="SET NULL", name="messages_reply_to_id_fkey"),
        ),
    )
    op.add_column(
        "conversations",
        sa.Column(
            "pinned_message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("messages.id", ondelete="SET NULL", name="conversations_pinned_message_id_fkey"),
        ),
    )


def downgrade() -> None:
    op.drop_column("conversations", "pinned_message_id")
    op.drop_column("messages", "reply_to_id")
    op.drop_column("messages", "edited_at")
