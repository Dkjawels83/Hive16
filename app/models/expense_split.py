import uuid
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ExpenseSplit(Base):
    __tablename__ = "expense_splits"

    __table_args__ = (
        UniqueConstraint(
            "expense_item_id",
            "member_id",
            name="uq_expense_splits_item_member",
        ),
        CheckConstraint(
            "amount >= 0",
            name="ck_expense_splits_amount_nonnegative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    expense_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("expense_items.id"),
        nullable=False,
        index=True,
    )

    member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("group_members.id"),
        nullable=False,
        index=True,
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )