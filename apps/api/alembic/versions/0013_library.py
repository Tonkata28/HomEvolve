"""library: documents uploaded by the manager, and offers grouped by topic

Revision ID: 0013
Revises: 0012
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None

TIMESTAMP = postgresql.TIMESTAMP(precision=3)
UUID = postgresql.UUID(as_uuid=True)


def _fk(name, table, ondelete="CASCADE", nullable=False):
    return sa.Column(name, UUID, sa.ForeignKey(f"{table}.id", ondelete=ondelete), nullable=nullable)


def _created():
    return sa.Column("created_at", TIMESTAMP, nullable=False, server_default=sa.func.current_timestamp())


def upgrade() -> None:
    category = postgresql.ENUM("RULES", "TECHNICAL", name="LibraryCategory")
    category.create(op.get_bind())
    category = postgresql.ENUM(name="LibraryCategory", create_type=False)

    op.create_table(
        "library_items",
        sa.Column("id", UUID, primary_key=True),
        _fk("condominium_id", "condominiums"),
        sa.Column("category", category, nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        _fk("document_id", "documents", "RESTRICT"),
        _fk("created_by_id", "users", "SET NULL", nullable=True),
        sa.Column("created_by_name", sa.Text(), nullable=False),
        _created(),
        sa.Column("removed_at", TIMESTAMP),
    )
    op.create_index("library_items_condominium_idx", "library_items", ["condominium_id", "category"])

    op.create_table(
        "offer_topics",
        sa.Column("id", UUID, primary_key=True),
        _fk("condominium_id", "condominiums"),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("note", sa.Text()),
        _fk("created_by_id", "users", "SET NULL", nullable=True),
        _created(),
    )
    op.create_index("offer_topics_condominium_id_idx", "offer_topics", ["condominium_id"])

    op.create_table(
        "offers",
        sa.Column("id", UUID, primary_key=True),
        _fk("topic_id", "offer_topics"),
        sa.Column("company", sa.Text(), nullable=False),
        sa.Column("amount_cents", sa.Integer(), nullable=False),
        sa.Column("valid_until", sa.Date()),
        _fk("document_id", "documents", "RESTRICT", nullable=True),
        _fk("created_by_id", "users", "SET NULL", nullable=True),
        sa.Column("created_by_name", sa.Text(), nullable=False),
        _created(),
        sa.Column("chosen_at", TIMESTAMP),
        sa.Column("chosen_note", sa.Text()),
        sa.CheckConstraint("amount_cents > 0", name="offers_amount_positive"),
    )
    op.create_index("offers_topic_id_idx", "offers", ["topic_id"])
    op.create_index(
        "offers_one_chosen_idx",
        "offers",
        ["topic_id"],
        unique=True,
        postgresql_where=sa.text("chosen_at IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_table("offers")
    op.drop_table("offer_topics")
    op.drop_table("library_items")
    op.execute('DROP TYPE "LibraryCategory"')
