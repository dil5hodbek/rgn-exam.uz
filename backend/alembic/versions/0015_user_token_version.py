"""Sign other devices out when a password changes: every token carries the
account's token_version, and a new password raises it. Tokens issued before
this release carry none and count as version 0, so nobody is signed out by
the upgrade itself.

Revision ID: 0015
"""
from alembic import op
import sqlalchemy as sa

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade():
    op.drop_column("users", "token_version")
