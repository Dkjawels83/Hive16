"""Small, indexed group summaries for the dashboard and spending charts."""
import uuid
from datetime import date
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import distinct, extract, func, select
from sqlalchemy.orm import Session

from app.calculators.debt_simplifier import simplify_debts
from app.models.expense import Expense
from app.models.expense_item import ExpenseItem
from app.models.settlement import Settlement
from app.schemas.analytics import AnalyticsResponse, CategorySpending, DashboardResponse, MonthlySpending
from app.schemas.settlement import TransferProposalResponse
from app.services.settlement_service import get_group_balances


def dashboard(db: Session, *, group_id: uuid.UUID, user_id: uuid.UUID) -> DashboardResponse:
    balances = get_group_balances(db, group_id=group_id, user_id=user_id)
    total = db.scalar(select(func.coalesce(func.sum(Expense.total_amount), 0)).where(Expense.group_id == group_id))
    count = db.scalar(select(func.count()).select_from(Settlement).where(
        Settlement.group_id == group_id, Settlement.status == "closed"))
    proposals = simplify_debts({balance.member_id: balance.net_balance for balance in balances})
    return DashboardResponse(
        group_id=group_id, total_expenses=Decimal(str(total)),
        current_cycle_expenses=sum((b.expenses_paid for b in balances), Decimal("0.00")),
        current_cycle_outstanding=sum((b.net_balance for b in balances if b.net_balance > 0), Decimal("0.00")),
        completed_hisaab_count=count, balances=balances,
        suggested_transfers=[TransferProposalResponse(
            payer_member_id=p.payer_member_id, receiver_member_id=p.receiver_member_id,
            amount=p.amount) for p in proposals],
    )


def analytics(db: Session, *, group_id: uuid.UUID, user_id: uuid.UUID,
              from_date: date | None, to_date: date | None) -> AnalyticsResponse:
    if from_date and to_date and from_date > to_date:
        raise HTTPException(status_code=422, detail="from_date cannot be after to_date")
    # Reuse the existing membership guard. This also verifies that the
    # current cycle's accounting is consistent.
    get_group_balances(db, group_id=group_id, user_id=user_id)
    conditions = [Expense.group_id == group_id]
    if from_date:
        conditions.append(Expense.expense_date >= from_date)
    if to_date:
        conditions.append(Expense.expense_date <= to_date)

    total, count = db.execute(select(
        func.coalesce(func.sum(Expense.total_amount), 0), func.count(distinct(Expense.id))
    ).where(*conditions)).one()
    category_rows = db.execute(select(
        ExpenseItem.category, func.sum(ExpenseItem.total_amount)
    ).join(Expense, Expense.id == ExpenseItem.expense_id).where(*conditions)
      .group_by(ExpenseItem.category).order_by(ExpenseItem.category)).all()
    year, month = extract("year", Expense.expense_date), extract("month", Expense.expense_date)
    month_rows = db.execute(select(year, month, func.sum(Expense.total_amount))
        .where(*conditions).group_by(year, month).order_by(year, month)).all()
    return AnalyticsResponse(
        group_id=group_id, from_date=from_date, to_date=to_date,
        total_amount=Decimal(str(total)), expense_count=count,
        categories=[CategorySpending(category=c, amount=Decimal(str(a))) for c, a in category_rows],
        monthly=[MonthlySpending(year=int(y), month=int(m), amount=Decimal(str(a))) for y, m, a in month_rows],
    )
