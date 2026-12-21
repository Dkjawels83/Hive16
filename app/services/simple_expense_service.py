"""Expenses funded by one or more group members, split equally."""
import uuid
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.calculators.person_day import MembershipPeriod, calculate_person_day_split
from app.models.expense import Expense
from app.models.expense_contribution import ExpenseContribution
from app.models.expense_item import ExpenseItem
from app.models.expense_split import ExpenseSplit
from app.models.group import Group
from app.models.group_member import GroupMember
from app.models.settlement import Settlement
from app.models.settlement_expense import SettlementExpense
from app.schemas.expense import SimpleExpenseCreate, ContributionUpdate
from app.services.expense_service import _build_expense_responses, MAX_AMOUNT


def _actor(db: Session, group_id: uuid.UUID, user_id: uuid.UUID):
    today = datetime.now(ZoneInfo('Asia/Kolkata')).date()
    group = db.scalar(select(Group).where(Group.id == group_id).with_for_update())
    actor = db.scalar(select(GroupMember).where(GroupMember.group_id == group_id,
        GroupMember.user_id == user_id, GroupMember.joined_date <= today,
        GroupMember.left_date.is_(None)))
    if not group or not actor:
        raise HTTPException(status_code=404, detail='Group not found')
    return actor, today


def _members(db, group_id, ids, period_start, period_end):
    members = db.scalars(select(GroupMember).where(GroupMember.group_id == group_id,
                                                   GroupMember.id.in_(ids))).all()
    if len(members) != len(ids):
        raise HTTPException(status_code=400, detail='People must belong to this group')
    if any(m.joined_date > period_end or (m.left_date is not None and m.left_date < period_start) for m in members):
        raise HTTPException(status_code=400, detail='Each person must have stayed during this period')
    return members


def _shares(total, period_start, period_end, members):
    periods = [MembershipPeriod(member_id=m.id, joined_date=m.joined_date, left_date=m.left_date) for m in members]
    try:
        return calculate_person_day_split(total, period_start, period_end, periods)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _authorize_contributions(actor, contributions):
    if actor.role not in ('owner', 'admin') and any(c.member_id != actor.id for c in contributions):
        raise HTTPException(status_code=403, detail='You can only change your own paid amount')


def create_simple_expense(db: Session, group_id: uuid.UUID, user_id: uuid.UUID, data: SimpleExpenseCreate):
    try:
        actor, today = _actor(db, group_id, user_id)
        if data.expense_date > today:
            raise HTTPException(status_code=400, detail='Expense date cannot be in the future')
        _authorize_contributions(actor, data.contributions)
        positive = [c for c in data.contributions if c.amount > 0]
        total = sum((c.amount for c in positive), Decimal('0.00'))
        if not positive or total > MAX_AMOUNT:
            raise HTTPException(status_code=400, detail='Enter a valid total paid amount')
        members = _members(db, group_id, set(data.member_ids) | {c.member_id for c in positive}, data.period_start, data.period_end)
        participants = [m for m in members if m.id in set(data.member_ids)]
        expense = Expense(group_id=group_id, paid_by_member_id=positive[0].member_id,
            created_by_user_id=user_id, title=data.title, expense_date=data.expense_date, total_amount=total)
        db.add(expense)
        db.flush()
        db.add_all([ExpenseContribution(expense_id=expense.id, member_id=c.member_id, amount=c.amount) for c in positive])
        item = ExpenseItem(expense_id=expense.id, name=data.title, category='other', quantity=Decimal('1'),
                           unit_price=total, total_amount=total, split_method='person_day',
                           period_start=data.period_start, period_end=data.period_end)
        db.add(item)
        db.flush()
        shares = _shares(total, data.period_start, data.period_end, participants)
        db.add_all([ExpenseSplit(expense_item_id=item.id, member_id=member_id, amount=amount)
                    for member_id, amount in shares.items()])
        db.flush()
        result = _build_expense_responses(db, [expense])[0]
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def update_contributions(db: Session, group_id: uuid.UUID, expense_id: uuid.UUID,
                         user_id: uuid.UUID, data: ContributionUpdate):
    try:
        actor, today = _actor(db, group_id, user_id)
        expense = db.scalar(select(Expense).where(Expense.group_id == group_id, Expense.id == expense_id))
        if not expense:
            raise HTTPException(status_code=404, detail='Expense not found')
        if actor.role not in ('owner', 'admin') and expense.created_by_user_id != user_id:
            raise HTTPException(status_code=403, detail='Only its creator or a group admin can update this expense')
        if db.scalar(select(SettlementExpense.id).join(Settlement, Settlement.id == SettlementExpense.settlement_id)
                     .where(SettlementExpense.expense_id == expense_id, Settlement.status == 'closed').limit(1)):
            raise HTTPException(status_code=409, detail='A completed expense cannot be changed')
        existing = list(db.scalars(select(ExpenseContribution).where(ExpenseContribution.expense_id == expense_id)).all())
        if not existing:
            raise HTTPException(status_code=409, detail='This expense uses the earlier expense format')
        _authorize_contributions(actor, data.contributions)
        items = list(db.scalars(select(ExpenseItem).where(ExpenseItem.expense_id == expense.id)).all())
        if len(items) != 1 or items[0].split_method != 'person_day' or items[0].period_start is None:
            raise HTTPException(status_code=409, detail='This expense cannot be edited with the simple editor')
        item = items[0]
        has_details = data.member_ids is not None
        if has_details and data.period_end > today:
            raise HTTPException(status_code=400, detail='Expense date cannot be in the future')
        period_start = data.period_start if has_details else item.period_start
        period_end = data.period_end if has_details else item.period_end
        contributions = {c.member_id: c.amount for c in existing}
        for c in data.contributions:
            if c.amount == 0:
                contributions.pop(c.member_id, None)
            else:
                contributions[c.member_id] = c.amount
        total = sum(contributions.values(), Decimal('0.00'))
        if not contributions or total > MAX_AMOUNT:
            raise HTTPException(status_code=400, detail='The total paid must be at least ₹0.01')
        member_ids = set(data.member_ids) if has_details else set(db.scalars(select(ExpenseSplit.member_id).where(ExpenseSplit.expense_item_id == item.id)).all())
        all_members = _members(db, group_id, member_ids | set(contributions), period_start, period_end)
        participants = [member for member in all_members if member.id in member_ids]
        shares = _shares(total, period_start, period_end, participants)
        if has_details:
            expense.title = data.title
            expense.expense_date = data.period_end
            item.name = data.title
            item.period_start = data.period_start
            item.period_end = data.period_end
        db.execute(delete(ExpenseContribution).where(ExpenseContribution.expense_id == expense.id))
        db.execute(delete(ExpenseSplit).where(ExpenseSplit.expense_item_id == item.id))
        db.add_all([ExpenseContribution(expense_id=expense.id, member_id=mid, amount=amount) for mid, amount in contributions.items()])
        db.add_all([ExpenseSplit(expense_item_id=item.id, member_id=mid, amount=amount) for mid, amount in shares.items()])
        expense.paid_by_member_id = next(iter(contributions))
        expense.total_amount = total
        item.unit_price = total
        item.total_amount = total
        db.flush()
        result = _build_expense_responses(db, [expense])[0]
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
