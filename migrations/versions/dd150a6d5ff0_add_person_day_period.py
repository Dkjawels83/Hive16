"""add person day period

Revision ID: dd150a6d5ff0
Revises: db3d36a29ed0
Create Date: 2026-12-17 16:05:46.894891

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "dd150a6d5ff0"
down_revision: Union[str, Sequence[str], None] = "db3d36a29ed0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "expense_items",
        sa.Column("period_start", sa.Date(), nullable=True),
    )

    op.add_column(
        "expense_items",
        sa.Column("period_end", sa.Date(), nullable=True),
    )

    op.create_check_constraint(
        "ck_expense_items_person_day_period",
        "expense_items",
        """
        (
            split_method = 'person_day'
            AND period_start IS NOT NULL
            AND period_end IS NOT NULL
            AND period_end >= period_start
        )
        OR
        (
            split_method <> 'person_day'
            AND period_start IS NULL
            AND period_end IS NULL
        )
        """,
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_expense_items_person_day_period",
        "expense_items",
        type_="check",
    )

    op.drop_column("expense_items", "period_end")
    op.drop_column("expense_items", "period_start")