import uuid
from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.group import Group
from app.models.group_member import GroupMember
from app.models.payment import Payment
from app.models.settlement import Settlement
from app.models.settlement_transfer import SettlementTransfer
from app.schemas.payment import PaymentCreate


IST = ZoneInfo("Asia/Kolkata")


def _active_membership(
    db: Session,
    *,
    group_id: uuid.UUID,
    user_id: uuid.UUID,
) -> GroupMember | None:
    today = datetime.now(IST).date()

    return db.scalar(
        select(GroupMember).where(
            GroupMember.group_id == group_id,
            GroupMember.user_id == user_id,
            GroupMember.joined_date <= today,
            GroupMember.left_date.is_(None),
        )
    )


def _lock_group_for_member(
    db: Session,
    *,
    group_id: uuid.UUID,
    user_id: uuid.UUID,
) -> GroupMember:
    """Lock a group and check that the requesting user is a member."""
    group = db.scalar(
        select(Group)
        .where(Group.id == group_id)
        .with_for_update()
    )

    membership = _active_membership(
        db,
        group_id=group_id,
        user_id=user_id,
    )

    if group is None or membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )

    return membership


def _get_transfer(
    db: Session,
    *,
    group_id: uuid.UUID,
    transfer_id: uuid.UUID,
    payer_member_id: uuid.UUID,
    receiver_member_id: uuid.UUID,
) -> SettlementTransfer:
    """Validate that a transfer belongs to the group and participants."""
    row = db.execute(
        select(SettlementTransfer, Settlement)
        .join(
            Settlement,
            Settlement.id == SettlementTransfer.settlement_id,
        )
        .where(
            SettlementTransfer.id == transfer_id,
            Settlement.group_id == group_id,
        )
    ).first()

    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Settlement transfer not found",
        )

    transfer, settlement = row

    if settlement.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="The settlement is not open for payments",
        )

    if (
        transfer.payer_member_id != payer_member_id
        or transfer.receiver_member_id != receiver_member_id
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payment participants do not match the transfer",
        )

    return transfer


def _confirmed_transfer_total(
    db: Session,
    *,
    transfer_id: uuid.UUID,
) -> Decimal:
    amount = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.settlement_transfer_id == transfer_id,
            Payment.status == "confirmed",
        )
    )

    return Decimal(amount)


def record_payment(
    db: Session,
    *,
    group_id: uuid.UUID,
    user_id: uuid.UUID,
    payment_data: PaymentCreate,
) -> Payment:
    """Record a pending payment from the current user."""
    try:
        payer = _lock_group_for_member(
            db,
            group_id=group_id,
            user_id=user_id,
        )

        today = datetime.now(IST).date()

        receiver = db.scalar(
            select(GroupMember).where(
                GroupMember.id == payment_data.receiver_member_id,
                GroupMember.group_id == group_id,
                GroupMember.joined_date <= today,
                GroupMember.left_date.is_(None),
            )
        )

        if receiver is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Active receiver not found",
            )

        if receiver.id == payer.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot pay yourself",
            )

        if payment_data.settlement_transfer_id is not None:
            transfer = _get_transfer(
                db,
                group_id=group_id,
                transfer_id=payment_data.settlement_transfer_id,
                payer_member_id=payer.id,
                receiver_member_id=receiver.id,
            )

            confirmed_total = _confirmed_transfer_total(
                db,
                transfer_id=transfer.id,
            )

            if confirmed_total + payment_data.amount > transfer.amount:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Payment exceeds the transfer's remaining amount",
                )

        payment = Payment(
            group_id=group_id,
            settlement_transfer_id=payment_data.settlement_transfer_id,
            payer_member_id=payer.id,
            receiver_member_id=receiver.id,
            recorded_by_user_id=user_id,
            amount=payment_data.amount,
            method=payment_data.method,
            status="pending",
            reference=payment_data.reference,
            notes=payment_data.notes,
        )

        db.add(payment)
        db.flush()
        db.refresh(payment)

        db.commit()
        db.refresh(payment)

        return payment

    except Exception:
        db.rollback()
        raise


def confirm_payment(
    db: Session,
    *,
    group_id: uuid.UUID,
    payment_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Payment:
    """Allow the receiver to confirm a pending payment."""
    try:
        receiver = _lock_group_for_member(
            db,
            group_id=group_id,
            user_id=user_id,
        )

        payment = db.scalar(
            select(Payment).where(
                Payment.id == payment_id,
                Payment.group_id == group_id,
            )
        )

        if payment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Payment not found",
            )

        if payment.receiver_member_id != receiver.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the receiver can confirm this payment",
            )

        if payment.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Payment is not pending",
            )

        if payment.settlement_transfer_id is not None:
            transfer = _get_transfer(
                db,
                group_id=group_id,
                transfer_id=payment.settlement_transfer_id,
                payer_member_id=payment.payer_member_id,
                receiver_member_id=payment.receiver_member_id,
            )

            confirmed_total = _confirmed_transfer_total(
                db,
                transfer_id=transfer.id,
            )

            if confirmed_total + payment.amount > transfer.amount:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Payment exceeds the transfer's remaining amount",
                )

        payment.status = "confirmed"
        payment.confirmed_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(payment)

        return payment

    except Exception:
        db.rollback()
        raise


def list_group_payments(
    db: Session,
    *,
    group_id: uuid.UUID,
    user_id: uuid.UUID,
    limit: int,
    offset: int,
) -> list[Payment]:
    """List payments for a current group member."""
    membership = _active_membership(
        db,
        group_id=group_id,
        user_id=user_id,
    )

    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )

    statement = (
        select(Payment)
        .where(Payment.group_id == group_id)
        .order_by(Payment.created_at.desc(), Payment.id.desc())
        .limit(limit)
        .offset(offset)
    )

    return list(db.scalars(statement).all())

def reject_payment(
    db: Session,
    *,
    group_id: uuid.UUID,
    payment_id: uuid.UUID,
    user_id: uuid.UUID,
) -> Payment:
    """Allow the receiver to reject a pending payment."""
    try:
        receiver = _lock_group_for_member(
            db,
            group_id=group_id,
            user_id=user_id,
        )

        payment = db.scalar(
            select(Payment).where(
                Payment.id == payment_id,
                Payment.group_id == group_id,
            )
        )

        if payment is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Payment not found",
            )

        if payment.receiver_member_id != receiver.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the receiver can reject this payment",
            )

        if payment.status != "pending":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Payment is not pending",
            )

        payment.status = "rejected"

        db.commit()
        db.refresh(payment)

        return payment

    except Exception:
        db.rollback()
        raise


def cancel_payment(db: Session, *, group_id: uuid.UUID, payment_id: uuid.UUID,
                   user_id: uuid.UUID) -> Payment:
    """Payer, owner, or admin can resolve an unconfirmed payment."""
    try:
        actor = _lock_group_for_member(db, group_id=group_id, user_id=user_id)
        payment = db.scalar(select(Payment).where(
            Payment.id == payment_id, Payment.group_id == group_id
        ))
        if payment is None:
            raise HTTPException(status_code=404, detail="Payment not found")
        if payment.recorded_by_user_id != user_id and actor.role not in ("owner", "admin"):
            raise HTTPException(status_code=403, detail="Only the payer or a group admin can cancel")
        if payment.status != "pending":
            raise HTTPException(status_code=409, detail="Payment is not pending")
        payment.status = "rejected"
        db.commit()
        db.refresh(payment)
        return payment
    except Exception:
        db.rollback()
        raise
