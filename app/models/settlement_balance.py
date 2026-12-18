import uuid
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SettlementBalance(Base):
    __tablename__ = "settlement_balances"

    __table_args__ = (
        UniqueConstraint(
            "settlement_id",
            "member_id",
            name="uq_settlement_balances_settlement_member",
        ),
        CheckConstraint(
            "amount_paid >= 0",
            name="ck_settlement_balances_amount_paid_nonnegative",
        ),
        CheckConstraint(
            "expense_share >= 0",
            name="ck_settlement_balances_expense_share_nonnegative",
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

    member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("group_members.id"),
        nullable=False,
        index=True,
    )

    amount_paid: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    expense_share: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )

    net_balance: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )