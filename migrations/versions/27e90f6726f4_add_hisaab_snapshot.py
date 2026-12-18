"""Preserve a completed hisaab exactly as it was at completion.

Revision ID: 27e90f6726f4
Revises: 643b08557acf
"""
from alembic import op
import sqlalchemy as sa

revision = "27e90f6726f4"
down_revision = "643b08557acf"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("settlements", sa.Column("snapshot", sa.JSON(), nullable=True))


def downgrade() -> None:
    # A downgrade must never silently delete completed financial snapshots.
    connection = op.get_bind()
    if connection.execute(sa.text("SELECT 1 FROM settlements WHERE snapshot IS NOT NULL LIMIT 1")).first():
        raise RuntimeError("Cannot downgrade while completed hisaab snapshots exist")
    op.drop_column("settlements", "snapshot")
