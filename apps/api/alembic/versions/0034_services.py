"""services: firms and tradespeople by region („Услуги“)

- buildings.region: one of the 28 regions, filled in here from the town where it is known.
- service_providers: tradespeople and firms recommended by neighbours, shown in the whole region.
- service_reviews: stars and a few words, one per person per provider.

Revision ID: 0034
Revises: 0033
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op
from app.providers.regions import region_of

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("buildings", sa.Column("region", sa.String(), nullable=True))
    connection = op.get_bind()
    for building_id, city in connection.execute(sa.text("SELECT id, city FROM buildings")).all():
        region = region_of(city or "")
        if region:
            connection.execute(
                sa.text("UPDATE buildings SET region = :region WHERE id = :id"),
                {"region": region, "id": building_id},
            )

    op.create_table(
        "service_providers",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("region", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("phone", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False, server_default=""),
        sa.Column(
            "building_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("buildings.id", ondelete="SET NULL", name="service_providers_building_id_fkey"),
            nullable=True,
        ),
        sa.Column(
            "created_by_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL", name="service_providers_created_by_id_fkey"),
            nullable=True,
        ),
        sa.Column(
            "created_at", postgresql.TIMESTAMP(precision=3), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("removed_at", postgresql.TIMESTAMP(precision=3), nullable=True),
    )
    op.create_index("service_providers_region_idx", "service_providers", ["region", "category"])
    op.create_table(
        "service_reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "provider_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey(
                "service_providers.id", ondelete="CASCADE", name="service_reviews_provider_id_fkey"
            ),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE", name="service_reviews_user_id_fkey"),
            nullable=False,
        ),
        sa.Column("author_name", sa.String(), nullable=False),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.String(), nullable=False, server_default=""),
        sa.Column(
            "created_at", postgresql.TIMESTAMP(precision=3), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("provider_id", "user_id", name="service_reviews_one_per_user"),
    )
    op.create_index("ix_service_reviews_provider_id", "service_reviews", ["provider_id"])


def downgrade() -> None:
    op.drop_table("service_reviews")
    op.drop_table("service_providers")
    op.drop_column("buildings", "region")
