import uuid

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class SettlementPayment(Base):
    __tablename__ = "settlement_payments"

    __table_args__ = (
        UniqueConstraint(
            "settlement_id",
            "payment_id",
            name="uq_settlement_payments_settlement_payment",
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

    payment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("payments.id"),
        nullable=False,
        index=True,
    )