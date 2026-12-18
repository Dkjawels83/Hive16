import uuid
from decimal import Decimal
from datetime import date
from sqlalchemy import CheckConstraint, Date, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ExpenseItem(Base):
    __tablename__ = "expense_items"

    __table_args__ = (
        CheckConstraint(
            "quantity > 0",
            name="ck_expense_items_quantity_positive",
        ),
        CheckConstraint(
            "unit_price >= 0",
            name="ck_expense_items_unit_price_nonnegative",
        ),
        CheckConstraint(
            "total_amount > 0",
            name="ck_expense_items_total_amount_positive",
        ),
        CheckConstraint(
            "split_method IN ('equal', 'custom', 'percentage', 'person_day')",
            name="ck_expense_items_split_method",
        ),
        CheckConstraint(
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
                name="ck_expense_items_person_day_period",
            ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    expense_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("expenses.id"),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    category: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="other",
    )

    quantity: Mapped[Decimal] = mapped_column(
        Numeric(12, 3),
        nullable=False,
    )

    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    total_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    split_method: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="equal",
    )
    period_start: Mapped[date | None] = mapped_column(
    Date,
    nullable=True,
    )

    period_end: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )