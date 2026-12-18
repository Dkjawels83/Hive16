"""Complete and review a manually settled expense cycle.

Completion is a user's declaration that the cycle is resolved externally.
It is not a confirmation that any money changed hands.
"""
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import exists, select
from sqlalchemy.orm import Session, defer

from app.calculators.debt_simplifier import simplify_debts
from app.models.expense import Expense
from app.models.group import Group
from app.models.group_member import GroupMember
from app.models.payment import Payment
from app.models.settlement import Settlement
from app.models.settlement_balance import SettlementBalance
from app.models.settlement_expense import SettlementExpense
from app.models.settlement_payment import SettlementPayment
from app.models.settlement_transfer import SettlementTransfer
from app.schemas.payment import PaymentResponse
from app.schemas.settlement import HisaabResponse
from app.services.expense_service import _build_expense_responses
from app.services.settlement_service import get_group_balances

IST = ZoneInfo("Asia/Kolkata")
MAX_AMOUNT = Decimal("9999999999.99")


def _membership(db: Session, group_id: uuid.UUID, user_id: uuid.UUID) -> GroupMember:
    today = datetime.now(IST).date()
    member = db.scalar(select(GroupMember).where(
        GroupMember.group_id == group_id,
        GroupMember.user_id == user_id,
        GroupMember.joined_date <= today,
        GroupMember.left_date.is_(None),
    ))
    if member is None:
        raise HTTPException(status_code=404, detail="Group not found")
    return member


def _uncompleted_expenses(db: Session, group_id: uuid.UUID) -> list[Expense]:
    already_closed = exists(select(1).select_from(SettlementExpense).join(
        Settlement, Settlement.id == SettlementExpense.settlement_id
    ).where(SettlementExpense.expense_id == Expense.id, Settlement.status == "closed"))
    return list(db.scalars(select(Expense).where(
        Expense.group_id == group_id, ~already_closed
    ).order_by(Expense.expense_date, Expense.created_at, Expense.id)).all())


def _uncompleted_payments(db: Session, group_id: uuid.UUID) -> list[Payment]:
    already_closed = exists(select(1).select_from(SettlementPayment).join(
        Settlement, Settlement.id == SettlementPayment.settlement_id
    ).where(SettlementPayment.payment_id == Payment.id, Settlement.status == "closed"))
    return list(db.scalars(select(Payment).where(
        Payment.group_id == group_id, Payment.status == "confirmed", ~already_closed
    ).order_by(Payment.created_at, Payment.id)).all())


def complete_hisaab(db: Session, *, group_id: uuid.UUID, user_id: uuid.UUID) -> HisaabResponse:
    """Atomically snapshot all currently open records and start a fresh cycle."""
    try:
        # All expense creation, member changes and payment mutations use this
        # same group row lock. New records cannot enter this snapshot midway.
        group = db.scalar(select(Group).where(Group.id == group_id).with_for_update())
        if group is None:
            raise HTTPException(status_code=404, detail="Group not found")
        member = _membership(db, group_id, user_id)
        if member.role not in ("owner", "admin"):
            raise HTTPException(status_code=403, detail="Only an owner or admin can complete a hisaab")

        pending = db.scalar(select(Payment.id).where(
            Payment.group_id == group_id, Payment.status == "pending"
        ).limit(1))
        if pending is not None:
            raise HTTPException(status_code=409, detail="Resolve pending payments before completing the hisaab")

        expenses = _uncompleted_expenses(db, group_id)
        payments = _uncompleted_payments(db, group_id)
        if not expenses and not payments:
            raise HTTPException(status_code=409, detail="There are no new expenses or confirmed payments to complete")
        if any(p.confirmed_at is None for p in payments):
            raise HTTPException(status_code=409, detail="A confirmed payment is missing its confirmation time")

        balances = get_group_balances(db, group_id=group_id, user_id=user_id)
        expense_total = sum((e.total_amount for e in expenses), Decimal("0.00"))
        payment_total = sum((p.amount for p in payments), Decimal("0.00"))
        # Detect broken foreign-group links or mismatching item allocations.
        if (sum((b.expenses_paid for b in balances), Decimal("0")) != expense_total
            or sum((b.expense_share for b in balances), Decimal("0")) != expense_total
            or sum((b.payments_sent for b in balances), Decimal("0")) != payment_total
            or sum((b.payments_received for b in balances), Decimal("0")) != payment_total):
            raise HTTPException(status_code=409, detail="Financial records are inconsistent; hisaab was not completed")
        if any(max(b.expenses_paid, b.expense_share, abs(b.net_balance)) > MAX_AMOUNT for b in balances):
            raise HTTPException(status_code=409, detail="A balance exceeds the supported amount")

        proposals = simplify_debts({b.member_id: b.net_balance for b in balances})
        dates = [expense.expense_date for expense in expenses]
        dates.extend(p.confirmed_at.astimezone(IST).date() for p in payments)
        now = datetime.now(timezone.utc)
        settlement = Settlement(
            group_id=group_id, created_by_user_id=user_id,
            period_start=min(dates), period_end=max(dates),
            status="closed", closed_at=now,
        )
        db.add(settlement)
        db.flush()
        db.add_all([SettlementExpense(settlement_id=settlement.id, expense_id=e.id) for e in expenses])
        db.add_all([SettlementPayment(settlement_id=settlement.id, payment_id=p.id) for p in payments])
        db.add_all([SettlementBalance(
            settlement_id=settlement.id, member_id=b.member_id,
            amount_paid=b.expenses_paid, expense_share=b.expense_share,
            net_balance=b.net_balance,
        ) for b in balances])

        transfers = [SettlementTransfer(
            settlement_id=settlement.id, payer_member_id=p.payer_member_id,
            receiver_member_id=p.receiver_member_id, amount=p.amount,
        ) for p in proposals]
        db.add_all(transfers)
        db.flush()
        expense_details = _build_expense_responses(db, expenses)
        settlement.snapshot = {
            "version": 1,
            "completion_mode": "manual_reset",
            "balances": [b.model_dump(mode="json") for b in balances],
            "transfers": [{
                "id": str(t.id), "payer_member_id": str(t.payer_member_id),
                "receiver_member_id": str(t.receiver_member_id), "amount": str(t.amount),
            } for t in transfers],
            "expenses": [e.model_dump(mode="json") for e in expense_details],
            "confirmed_payments": [PaymentResponse.model_validate(p).model_dump(mode="json") for p in payments],
        }
        db.flush()
        db.refresh(settlement)
        result = HisaabResponse.model_validate(settlement)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def list_hisaab(db: Session, *, group_id: uuid.UUID, user_id: uuid.UUID,
                limit: int, offset: int) -> list[Settlement]:
    _membership(db, group_id, user_id)
    return list(db.scalars(select(Settlement).where(
        Settlement.group_id == group_id, Settlement.status == "closed"
    ).options(defer(Settlement.snapshot))
      .order_by(Settlement.closed_at.desc(), Settlement.id.desc()).limit(limit).offset(offset)).all())


def get_hisaab(db: Session, *, group_id: uuid.UUID, settlement_id: uuid.UUID,
               user_id: uuid.UUID) -> Settlement:
    _membership(db, group_id, user_id)
    settlement = db.scalar(select(Settlement).where(
        Settlement.group_id == group_id, Settlement.id == settlement_id,
        Settlement.status == "closed",
    ))
    if settlement is None:
        raise HTTPException(status_code=404, detail="Completed hisaab not found")
    return settlement
