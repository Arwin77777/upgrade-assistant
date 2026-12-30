"""${message}

Revision ID: ${up_revision}
Revises: ${down_revision | comma,n}
Created: ${create_date}
"""

from alembic import op

revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}
branch_labels = ${repr(branch_labels)}
depends_on = ${repr(depends_on)}


def upgrade() -> None:
    op.execute(
        """
        -- Write the CREATE statements here.
        """
    )


def downgrade() -> None:
    op.execute(
        """
        -- Undo upgrade() here, in reverse order.
        """
    )
