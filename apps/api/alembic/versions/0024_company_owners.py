"""people: a company can own a unit (ЗУЕС чл. 7, ал. 2, т. 3; чл. 14, ал. 2)

The house book names the company with its ЕИК/БУЛСТАТ and an e-mail. A person with an account
acts for it in the app: the company's manager or someone it authorised.

Revision ID: 0024
Revises: 0023
"""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("people", sa.Column("kind", sa.String(), server_default="PERSON", nullable=False))
    op.add_column("people", sa.Column("eik", sa.String()))
    op.add_column("people", sa.Column("email", sa.String()))
    op.add_column(
        "people",
        sa.Column(
            "representative_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("people.id", ondelete="SET NULL"),
        ),
    )
    op.create_index("people_representative_idx", "people", ["representative_id"])


def downgrade() -> None:
    op.drop_index("people_representative_idx", table_name="people")
    op.drop_column("people", "representative_id")
    op.drop_column("people", "email")
    op.drop_column("people", "eik")
    op.drop_column("people", "kind")
