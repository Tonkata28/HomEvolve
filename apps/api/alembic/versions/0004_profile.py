"""Verified profile changes and notification preferences."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as pg

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    for name, kind in [
        ("phone", sa.String()),
        ("phone_verified_at", pg.TIMESTAMP(precision=3)),
        ("password_changed_at", pg.TIMESTAMP(precision=3)),
    ]:
        op.add_column("users", sa.Column(name, kind, nullable=True))
    op.create_table(
        "profile_changes",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        *[
            sa.Column(n, sa.String(), nullable=False)
            for n in ["kind", "value", "target", "code_hash", "credential_hash"]
        ],
        sa.Column("expires_at", pg.TIMESTAMP(precision=3), nullable=False),
        sa.Column("created_at", pg.TIMESTAMP(precision=3), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("used_at", pg.TIMESTAMP(precision=3)),
    )
    op.create_index("ix_profile_changes_user_id", "profile_changes", ["user_id"])
    op.create_table(
        "notification_preferences",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id", pg.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "building_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("buildings.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("settings", pg.JSONB(), nullable=False),
        sa.UniqueConstraint("user_id", "building_id"),
    )


def downgrade():
    op.drop_table("notification_preferences")
    op.drop_table("profile_changes")
    for name in ["password_changed_at", "phone_verified_at", "phone"]:
        op.drop_column("users", name)
