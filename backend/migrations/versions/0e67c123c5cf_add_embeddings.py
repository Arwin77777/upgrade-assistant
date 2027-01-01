"""add embeddings

Revision ID: 0e67c123c5cf
Revises: 04af67e88e1a
Created: 2027-01-01 19:03:51.197310
"""

from alembic import op

revision = "0e67c123c5cf"
down_revision = "04af67e88e1a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE EXTENSION IF NOT EXISTS vector;

        -- 1536 numbers is the size that text-embedding-3-small returns.
        -- NULL means app.embed has not processed the change yet.
        --
        -- There is no vector index on purpose. An index finds close matches quickly
        -- but can miss some, and the version filter leaves at most about a thousand
        -- rows, which Postgres can compare exactly.
        ALTER TABLE changes ADD COLUMN embedding vector(1536);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE changes DROP COLUMN embedding;
        DROP EXTENSION vector;
        """
    )
