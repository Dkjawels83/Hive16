"""allow guest group members

Revision ID: 643b08557acf
Revises: cbb6c8b9c52a
Create Date: 2026-12-17 16:56:15.948728

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "643b08557acf"
down_revision: Union[str, Sequence[str], None] = "cbb6c8b9c52a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "group_members",
        sa.Column("guest_name", sa.String(length=100), nullable=True),
    )

    op.alter_column(
        "group_members",
        "user_id",
        existing_type=sa.Uuid(),
        nullable=True,
    )

    op.create_check_constraint(
        "ck_group_members_account_or_guest",
        "group_members",
        """
        (
            user_id IS NOT NULL
            AND guest_name IS NULL
        )
        OR
        (
            user_id IS NULL
            AND guest_name IS NOT NULL
            AND length(trim(guest_name)) > 0
        )
        """,
    )


def downgrade() -> None:
    # A guest cannot fit the previous schema, which required a user_id.
    # Stop the downgrade instead of deleting guest records.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM group_members WHERE user_id IS NULL
            ) THEN
                RAISE EXCEPTION
                    'Cannot downgrade while guest memberships exist';
            END IF;
        END
        $$;
        """
    )

    op.drop_constraint(
        "ck_group_members_account_or_guest",
        "group_members",
        type_="check",
    )

    op.alter_column(
        "group_members",
        "user_id",
        existing_type=sa.Uuid(),
        nullable=False,
    )

    op.drop_column("group_members", "guest_name")