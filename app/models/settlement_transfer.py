import uuid
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SettlementTransfer(Base):
    __tablename__ = "settlement_transfers"

    __table_args__ = (
        CheckConstraint(
            "amount > 0",
            name="ck_settlement_transfers_amount_positive",
        ),
        CheckConstraint(
            "payer_member_id <> receiver_member_id",
            name="ck_settlement_transfers_different_members",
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

    payer_member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("group_members.id"),
        nullable=False,
        index=True,
    )

    receiver_member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("group_members.id"),
        nullable=False,
        index=True,
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2),
        nullable=False,
    )