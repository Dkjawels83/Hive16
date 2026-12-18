import uuid

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SettlementExpense(Base):
    __tablename__ = "settlement_expenses"

    __table_args__ = (
        UniqueConstraint(
            "settlement_id",
            "expense_id",
            name="uq_settlement_expenses_settlement_expense",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    settlement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("settlements.id"),
        nullable=False,
        index=True,
    )

    expense_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("expenses.id"),
        nullable=False,
        index=True,
    )