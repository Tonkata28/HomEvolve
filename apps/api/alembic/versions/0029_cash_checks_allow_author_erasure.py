"""cash checks: let a deleted account clear author_id

The append-only trigger on cash_checks refused every UPDATE, including the one PostgreSQL runs for
`author_id ... ON DELETE SET NULL`, so a controller who had recorded a check could not delete their
account. Like the cash book (0007), the only change allowed is that reference going to NULL; the
name stays in author_name and every other column stays as written.

Revision ID: 0029
Revises: 0028
"""

from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION cash_checks_are_append_only() RETURNS trigger AS $$
        BEGIN
            IF TG_OP = 'UPDATE'
               AND OLD.author_id IS NOT NULL AND NEW.author_id IS NULL
               AND (to_jsonb(NEW) - 'author_id') = (to_jsonb(OLD) - 'author_id') THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION 'cash_checks is append-only';
        END;
        $$ LANGUAGE plpgsql;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION cash_checks_are_append_only() RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'cash_checks is append-only';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
