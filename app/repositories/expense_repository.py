from sqlalchemy.orm import Session
import uuid

from sqlalchemy import select
from app.models.expense import Expense
from app.models.expense_item import ExpenseItem
from app.models.expense_split import ExpenseSplit
from app.models.settlement import Settlement
from app.models.settlement_expense import SettlementExpense


def add_expense(db: Session, expense: Expense) -> Expense:
    """Add an expense to the current transaction."""
    db.add(expense)
    db.flush()
    return expense




def add_expense_item(
    db: Session,
    item: ExpenseItem,
) -> ExpenseItem:
    """Add an item to the current transaction."""
    db.add(item)
    db.flush()
    return item


def add_expense_splits(
    db: Session,
    splits: list[ExpenseSplit],
) -> None:
    """Add item splits to the current transaction."""
    db.add_all(splits)


def get_expense_by_id(
    db: Session,
    *,
    group_id: uuid.UUID,
    expense_id: uuid.UUID,
) -> Expense | None:
    """Find an expense within a group."""
    statement = select(Expense).where(
        Expense.id == expense_id,
        Expense.group_id == group_id,
    )

    return db.scalar(statement)


def list_group_expenses(
    db: Session,
    *,
    group_id: uuid.UUID,
    limit: int,
    offset: int,
    completed: bool | None = None,
) -> list[Expense]:
    """List a page of group expenses."""
    closed_link = select(SettlementExpense.id).join(
        Settlement, Settlement.id == SettlementExpense.settlement_id
    ).where(SettlementExpense.expense_id == Expense.id, Settlement.status == "closed").exists()
    statement = select(Expense).where(Expense.group_id == group_id)
    if completed is not None:
        statement = statement.where(closed_link if completed else ~closed_link)
    statement = (
        statement
        .order_by(
            Expense.expense_date.desc(),
            Expense.created_at.desc(),
            Expense.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    return list(db.scalars(statement).all())


def get_items_for_expenses(
    db: Session,
    *,
    expense_ids: list[uuid.UUID],
) -> list[ExpenseItem]:
    """Fetch items for several expenses in one query."""
    if not expense_ids:
        return []

    statement = (
        select(ExpenseItem)
        .where(ExpenseItem.expense_id.in_(expense_ids))
        .order_by(ExpenseItem.id)
    )

    return list(db.scalars(statement).all())


def get_splits_for_items(
    db: Session,
    *,
    item_ids: list[uuid.UUID],
) -> list[ExpenseSplit]:
    """Fetch splits for several items in one query."""
    if not item_ids:
        return []

    statement = (
        select(ExpenseSplit)
        .where(ExpenseSplit.expense_item_id.in_(item_ids))
        .order_by(ExpenseSplit.member_id)
    )

    return list(db.scalars(statement).all())
