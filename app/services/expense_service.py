import uuid
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from zoneinfo import ZoneInfo
from fastapi import HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from app.calculators.custom_split import (
    calculate_custom_split,
    calculate_percentage_split,
)
from app.calculators.equal_split import calculate_equal_split
from app.models.expense import Expense
from app.models.expense_contribution import ExpenseContribution
from app.models.expense_item import ExpenseItem
from app.models.expense_split import ExpenseSplit
from app.models.group import Group
from app.models.group_member import GroupMember
from app.models.settlement import Settlement
from app.models.settlement_expense import SettlementExpense
from app.repositories.expense_repository import (
    add_expense,
    add_expense_item,
    add_expense_splits,
    get_expense_by_id,
    get_items_for_expenses,
    get_splits_for_items,
    list_group_expenses,
)
from app.schemas.expense import (
    ExpenseCreate,
    ExpenseItemResponse,
    ExpenseResponse,
    ExpenseSplitResponse,
)

from app.calculators.person_day import (
    MembershipPeriod,
    calculate_person_day_split,
)

IST = ZoneInfo("Asia/Kolkata")
CENT = Decimal("0.01")
MAX_AMOUNT = Decimal("9999999999.99")


def create_group_expense(
    db: Session,
    *,
    group_id: uuid.UUID,
    user_id: uuid.UUID,
    expense_data: ExpenseCreate,
    expense_id: uuid.UUID | None = None,
) -> ExpenseResponse:
    """Create or replace an open expense and its allocations atomically."""
    today = datetime.now(IST).date()

    if expense_data.expense_date > today:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Expense date cannot be in the future",
        )

    try:
        # Membership changes also lock this group, preventing a member
        # from being removed while the expense is being created.
        group = db.scalar(
            select(Group)
            .where(Group.id == group_id)
            .with_for_update()
        )

        if group is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Group not found",
            )

        actor_membership = db.scalar(
            select(GroupMember).where(
                GroupMember.group_id == group_id,
                GroupMember.user_id == user_id,
                GroupMember.joined_date <= today,
                GroupMember.left_date.is_(None),
            )
        )

        if actor_membership is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Group not found",
            )

        # Ordinary members may record only money they themselves paid.
        if actor_membership.role not in ("owner", "admin") and expense_data.paid_by_member_id != actor_membership.id:
            raise HTTPException(status_code=403, detail="You can only record expenses paid by yourself")

        existing_expense = None
        if expense_id is not None:
            existing_expense = db.scalar(select(Expense).where(
                Expense.id == expense_id, Expense.group_id == group_id
            ))
            if existing_expense is None:
                raise HTTPException(status_code=404, detail="Expense not found")
            if existing_expense.created_by_user_id != user_id and actor_membership.role not in ("owner", "admin"):
                raise HTTPException(status_code=403, detail="Only its creator or a group admin can update this expense")
            if actor_membership.role not in ("owner", "admin") and existing_expense.paid_by_member_id != actor_membership.id:
                raise HTTPException(status_code=403, detail="Only a group admin can edit an expense paid by another person")
            if db.scalar(select(ExpenseContribution.id).where(ExpenseContribution.expense_id == expense_id).limit(1)) is not None:
                raise HTTPException(status_code=409, detail="Use the contribution editor for this expense")
            completed = db.scalar(select(SettlementExpense.id).join(
                Settlement, Settlement.id == SettlementExpense.settlement_id
            ).where(SettlementExpense.expense_id == expense_id, Settlement.status == "closed").limit(1))
            if completed is not None:
                raise HTTPException(status_code=409, detail="A completed expense cannot be changed")

        member_ids = {expense_data.paid_by_member_id}

        for item_data in expense_data.items:
            member_ids.update(item_data.member_ids)

        members = db.scalars(
            select(GroupMember).where(
                GroupMember.group_id == group_id,
                GroupMember.id.in_(member_ids),
            )
        ).all()

        members_by_id = {member.id: member for member in members}

        if len(members_by_id) != len(member_ids):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Payer and participants must belong to this group",
            )

        payer = members_by_id[expense_data.paid_by_member_id]

        if (
            payer.joined_date > expense_data.expense_date
            or (
                payer.left_date is not None
                and payer.left_date < expense_data.expense_date
            )
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The payer must belong to the group on the expense date",
            )

        for item_data in expense_data.items:
            if item_data.split_method == "person_day":
                if item_data.period_end > expense_data.expense_date:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Person-day period cannot end after the expense date",
                    )

                # The calculator validates each participant's period overlap.
                continue

            for member_id in item_data.member_ids:
                member = members_by_id[member_id]

                if (
                    member.joined_date > expense_data.expense_date
                    or (
                        member.left_date is not None
                        and member.left_date < expense_data.expense_date
                    )
                ):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=(
                            "Item participants must belong to the group "
                            "on the expense date"
                        ),
                    )

        calculated_items = []
        expense_total = Decimal("0.00")

        for item_data in expense_data.items:
            item_total = (
                item_data.quantity * item_data.unit_price
            ).quantize(CENT, rounding=ROUND_HALF_UP)

            if item_total <= 0 or item_total > MAX_AMOUNT:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Each item total must be between 0.01 and 9999999999.99",
                )

            try:
                if item_data.split_method == "equal":
                    shares = calculate_equal_split(
                        item_total,
                        item_data.member_ids,
                    )

                elif item_data.split_method == "person_day":
                    membership_periods = [
                        MembershipPeriod(
                            member_id=member_id,
                            joined_date=members_by_id[member_id].joined_date,
                            left_date=members_by_id[member_id].left_date,
                        )
                        for member_id in item_data.member_ids
                    ]

                    shares = calculate_person_day_split(
                        total_amount=item_total,
                        period_start=item_data.period_start,
                        period_end=item_data.period_end,
                        memberships=membership_periods,
                    )

                else:
                    allocation_values = {
                        allocation.member_id: allocation.value
                        for allocation in item_data.allocations
                    }

                    if item_data.split_method == "custom":
                        shares = calculate_custom_split(
                            item_total,
                            allocation_values,
                        )
                    else:
                        shares = calculate_percentage_split(
                            item_total,
                            allocation_values,
                        )

            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(exc),
                ) from exc

            calculated_items.append((item_data, item_total, shares))
            expense_total += item_total

        if expense_total > MAX_AMOUNT:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Expense total exceeds the supported amount",
            )

        if existing_expense is None:
            expense = add_expense(db, Expense(
                group_id=group_id,
                paid_by_member_id=expense_data.paid_by_member_id,
                created_by_user_id=user_id,
                title=expense_data.title,
                description=expense_data.description,
                expense_date=expense_data.expense_date,
                total_amount=expense_total,
            ))
        else:
            expense = existing_expense
            item_ids = select(ExpenseItem.id).where(ExpenseItem.expense_id == expense.id)
            db.execute(delete(ExpenseSplit).where(ExpenseSplit.expense_item_id.in_(item_ids)))
            db.execute(delete(ExpenseItem).where(ExpenseItem.expense_id == expense.id))
            expense.paid_by_member_id = expense_data.paid_by_member_id
            expense.title = expense_data.title
            expense.description = expense_data.description
            expense.expense_date = expense_data.expense_date
            expense.total_amount = expense_total
            db.flush()

        item_responses = []

        for item_data, item_total, shares in calculated_items:
            item = add_expense_item(
                db,
                ExpenseItem(
                    expense_id=expense.id,
                    name=item_data.name,
                    category=item_data.category,
                    quantity=item_data.quantity,
                    unit_price=item_data.unit_price,
                    total_amount=item_total,
                    split_method=item_data.split_method,
                    period_start=item_data.period_start,
                    period_end=item_data.period_end,
                ),
            )

            splits = [
                ExpenseSplit(
                    expense_item_id=item.id,
                    member_id=member_id,
                    amount=amount,
                )
                for member_id, amount in shares.items()
            ]

            add_expense_splits(db, splits)

            item_responses.append(
                ExpenseItemResponse(
                    id=item.id,
                    name=item.name,
                    category=item.category,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    total_amount=item.total_amount,
                    split_method=item.split_method,
                    period_start=item.period_start,
                    period_end=item.period_end,
                    splits=[
                        ExpenseSplitResponse(
                            member_id=member_id,
                            amount=amount,
                        )
                        for member_id, amount in shares.items()
                    ],
                )
            )

        # Flush all splits before building the response and committing.
        db.flush()
        db.refresh(expense)

        result = ExpenseResponse(
            id=expense.id,
            group_id=expense.group_id,
            paid_by_member_id=expense.paid_by_member_id,
            created_by_user_id=expense.created_by_user_id,
            title=expense.title,
            description=expense.description,
            expense_date=expense.expense_date,
            total_amount=expense.total_amount,
            created_at=expense.created_at,
            updated_at=expense.updated_at,
            items=item_responses,
        )

        db.commit()
        return result

    except Exception:
        db.rollback()
        raise


def _require_current_group_member(
    db: Session,
    *,
    group_id: uuid.UUID,
    user_id: uuid.UUID,
) -> None:
    """Prevent users from reading another group's expenses."""
    today = datetime.now(IST).date()

    membership_id = db.scalar(
        select(GroupMember.id).where(
            GroupMember.group_id == group_id,
            GroupMember.user_id == user_id,
            GroupMember.joined_date <= today,
            GroupMember.left_date.is_(None),
        )
    )

    if membership_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )


def _build_expense_responses(
    db: Session,
    expenses: list[Expense],
) -> list[ExpenseResponse]:
    """Build expense responses using batched item and split queries."""
    if not expenses:
        return []

    expense_ids = [expense.id for expense in expenses]

    completed_ids = set(db.scalars(
        select(SettlementExpense.expense_id)
        .join(Settlement, Settlement.id == SettlementExpense.settlement_id)
        .where(SettlementExpense.expense_id.in_(expense_ids), Settlement.status == "closed")
    ).all())

    contributions_by_expense = {}
    for contribution in db.scalars(select(ExpenseContribution).where(ExpenseContribution.expense_id.in_(expense_ids))).all():
        contributions_by_expense.setdefault(contribution.expense_id, []).append(ExpenseSplitResponse(member_id=contribution.member_id, amount=contribution.amount))

    items = get_items_for_expenses(
        db,
        expense_ids=expense_ids,
    )

    item_ids = [item.id for item in items]

    splits = get_splits_for_items(
        db,
        item_ids=item_ids,
    )

    splits_by_item: dict[uuid.UUID, list[ExpenseSplitResponse]] = {}

    for split in splits:
        splits_by_item.setdefault(split.expense_item_id, []).append(
            ExpenseSplitResponse(
                member_id=split.member_id,
                amount=split.amount,
            )
        )

    items_by_expense: dict[uuid.UUID, list[ExpenseItemResponse]] = {}

    for item in items:
        items_by_expense.setdefault(item.expense_id, []).append(
            ExpenseItemResponse(
                id=item.id,
                name=item.name,
                category=item.category,
                quantity=item.quantity,
                unit_price=item.unit_price,
                total_amount=item.total_amount,
                split_method=item.split_method,
                period_start=item.period_start,
                period_end=item.period_end,
                splits=splits_by_item.get(item.id, []),
                
            )
        )

    return [
        ExpenseResponse(
            id=expense.id,
            group_id=expense.group_id,
            paid_by_member_id=expense.paid_by_member_id,
            created_by_user_id=expense.created_by_user_id,
            title=expense.title,
            description=expense.description,
            expense_date=expense.expense_date,
            total_amount=expense.total_amount,
            created_at=expense.created_at,
            updated_at=expense.updated_at,
            items=items_by_expense.get(expense.id, []),
            is_completed=expense.id in completed_ids,
            contributions=contributions_by_expense.get(expense.id, []),
        )
        for expense in expenses
    ]


def get_group_expenses(
    db: Session,
    *,
    group_id: uuid.UUID,
    user_id: uuid.UUID,
    limit: int,
    offset: int,
    completed: bool | None = None,
) -> list[ExpenseResponse]:
    """Return a page of expenses for an authorized group member."""
    _require_current_group_member(
        db,
        group_id=group_id,
        user_id=user_id,
    )

    expenses = list_group_expenses(
        db,
        group_id=group_id,
        limit=limit,
        offset=offset,
        completed=completed,
    )

    return _build_expense_responses(db, expenses)


def get_group_expense(
    db: Session,
    *,
    group_id: uuid.UUID,
    expense_id: uuid.UUID,
    user_id: uuid.UUID,
) -> ExpenseResponse:
    """Return one expense for an authorized group member."""
    _require_current_group_member(
        db,
        group_id=group_id,
        user_id=user_id,
    )

    expense = get_expense_by_id(
        db,
        group_id=group_id,
        expense_id=expense_id,
    )

    if expense is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Expense not found",
        )

    return _build_expense_responses(db, [expense])[0]
