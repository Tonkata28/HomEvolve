"""chat: conversations, members, personal state, messages, attachments, blocks, contact sharing

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

TIMESTAMP = postgresql.TIMESTAMP(precision=3)
UUID = postgresql.UUID(as_uuid=True)
SHARING = ("share_entrance", "share_unit", "share_phone", "share_email")


def _id():
    return sa.Column("id", UUID, primary_key=True)


def _created():
    return sa.Column("created_at", TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp())


def _fk(name, table, ondelete, nullable=False, index=False):
    return sa.Column(
        name, UUID, sa.ForeignKey(f"{table}.id", ondelete=ondelete), nullable=nullable, index=index
    )


def upgrade() -> None:
    # CONTACTS01: what neighbours may see about me. Everything is private until I switch it on.
    for column in SHARING:
        op.add_column("users", sa.Column(column, sa.Boolean(), nullable=False, server_default=sa.false()))

    kind = postgresql.ENUM("BUILDING", "DIRECT", "GROUP", name="ConversationKind")
    message_kind = postgresql.ENUM("TEXT", "ANNOUNCEMENT", name="MessageKind")
    attachment_kind = postgresql.ENUM("IMAGE", "VIDEO", "DOCUMENT", name="AttachmentKind")
    for enum in (kind, message_kind, attachment_kind):
        enum.create(op.get_bind())
    kind, message_kind, attachment_kind = (
        postgresql.ENUM(name=e.name, create_type=False) for e in (kind, message_kind, attachment_kind)
    )

    op.create_table(
        "chat_attachments",
        _id(),
        _fk("building_id", "buildings", "CASCADE", index=True),
        _fk("uploaded_by_id", "users", "SET NULL", nullable=True),
        sa.Column("kind", attachment_kind, nullable=False),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        _created(),
    )
    op.create_table(
        "conversations",
        _id(),
        _fk("building_id", "buildings", "CASCADE", index=True),
        sa.Column("kind", kind, nullable=False),
        sa.Column("name", sa.Text()),
        _fk("photo_id", "chat_attachments", "SET NULL", nullable=True),
        sa.Column("direct_key", sa.Text(), unique=True),
        _fk("created_by_id", "users", "SET NULL", nullable=True),
        _created(),
        sa.Column("last_message_at", TIMESTAMP),
    )
    # One building chat per building, enforced by the database.
    op.create_index(
        "conversations_one_building_chat",
        "conversations",
        ["building_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'BUILDING'"),
    )
    op.create_table(
        "conversation_members",
        _id(),
        _fk("conversation_id", "conversations", "CASCADE", index=True),
        _fk("user_id", "users", "CASCADE", index=True),
        sa.Column("joined_at", TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp()),
        sa.Column("left_at", TIMESTAMP),
        sa.UniqueConstraint("conversation_id", "user_id"),
    )
    op.create_table(
        "conversation_states",
        _id(),
        _fk("conversation_id", "conversations", "CASCADE"),
        _fk("user_id", "users", "CASCADE", index=True),
        sa.Column("last_read_at", TIMESTAMP),
        sa.Column("manual_unread", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("pinned_at", TIMESTAMP),
        sa.Column("hidden_at", TIMESTAMP),
        sa.Column("cleared_at", TIMESTAMP),
        sa.Column("muted_until", TIMESTAMP),
        sa.UniqueConstraint("conversation_id", "user_id"),
    )
    op.create_table(
        "messages",
        _id(),
        _fk("conversation_id", "conversations", "CASCADE"),
        _fk("sender_id", "users", "SET NULL", nullable=True),
        sa.Column("client_id", UUID, nullable=False),
        sa.Column("kind", message_kind, nullable=False),
        sa.Column("text", sa.Text(), nullable=False, server_default=""),
        _fk("attachment_id", "chat_attachments", "SET NULL", nullable=True),
        _created(),
        sa.UniqueConstraint("sender_id", "client_id", name="messages_once_per_client_id"),
        sa.CheckConstraint("text <> '' OR attachment_id IS NOT NULL", name="messages_not_empty"),
    )
    op.create_index("messages_conversation_idx", "messages", ["conversation_id", "created_at"])
    op.create_table(
        "user_blocks",
        _id(),
        _fk("blocker_id", "users", "CASCADE", index=True),
        _fk("blocked_id", "users", "CASCADE"),
        _created(),
        sa.UniqueConstraint("blocker_id", "blocked_id"),
    )


def downgrade() -> None:
    for table in ("user_blocks", "messages", "conversation_states", "conversation_members", "conversations"):
        op.drop_table(table)
    op.drop_table("chat_attachments")
    for name in ("AttachmentKind", "MessageKind", "ConversationKind"):
        op.execute(f'DROP TYPE "{name}"')
    for column in SHARING:
        op.drop_column("users", column)
