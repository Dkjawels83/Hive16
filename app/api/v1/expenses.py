import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.expense import ExpenseCreate, ExpenseResponse, SimpleExpenseCreate, ContributionUpdate
from app.services.simple_expense_service import create_simple_expense, update_contributions
from app.services.expense_service import (
    create_group_expense,
    get_group_expense,
    get_group_expenses,
)


router = APIRouter(tags=["Expenses"])


@router.post(
    "/groups/{group_id}/expenses",
    response_model=ExpenseResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_expense(
    group_id: uuid.UUID,
    expense_data: ExpenseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create an item-wise expense using equal, custom, percentage or person-day splits."""
    return create_group_expense(
        db,
        group_id=group_id,
        user_id=current_user.id,
        expense_data=expense_data,
    )


@router.put("/groups/{group_id}/expenses/{expense_id}", response_model=ExpenseResponse)
def update_expense(group_id: uuid.UUID, expense_id: uuid.UUID, expense_data: ExpenseCreate,
                   db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Replace an open expense and recalculate its splits. Completed history is immutable."""
    return create_group_expense(db, group_id=group_id, user_id=current_user.id,
                                expense_data=expense_data, expense_id=expense_id)


@router.get(
    "/groups/{group_id}/expenses",
    response_model=list[ExpenseResponse],
)
def list_expenses(
    group_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    completed: bool | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List a page of the group's expenses."""
    return get_group_expenses(
        db,
        group_id=group_id,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
        completed=completed,
    )


@router.get(
    "/groups/{group_id}/expenses/{expense_id}",
    response_model=ExpenseResponse,
)
def get_expense(
    group_id: uuid.UUID,
    expense_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get one expense, including its items and splits."""
    return get_group_expense(
        db,
        group_id=group_id,
        expense_id=expense_id,
        user_id=current_user.id,
    )


@router.post('/groups/{group_id}/simple-expenses', response_model=ExpenseResponse, status_code=201)
def create_simple(group_id: uuid.UUID, expense_data: SimpleExpenseCreate,
                  db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return create_simple_expense(db, group_id, current_user.id, expense_data)


@router.put('/groups/{group_id}/expenses/{expense_id}/contributions', response_model=ExpenseResponse)
def edit_contributions(group_id: uuid.UUID, expense_id: uuid.UUID, contribution_data: ContributionUpdate,
                       db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return update_contributions(db, group_id, expense_id, current_user.id, contribution_data)
