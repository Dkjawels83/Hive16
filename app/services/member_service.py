import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.group import Group
from app.models.group_member import GroupMember
from app.models.user import User
from app.schemas.member import (
    GuestMemberCreate,
    MemberCreate,
    MemberResponse,
    MemberRoleUpdate,
    MemberDatesUpdate,
)


IST = ZoneInfo("Asia/Kolkata")


def _today() -> date:
    return datetime.now(IST).date()


def _get_current_membership(
    db: Session,
    *,
    group_id: uuid.UUID,
    user_id: uuid.UUID,
    today: date,
) -> GroupMember | None:
    statement = select(GroupMember).where(
        GroupMember.group_id == group_id,
        GroupMember.user_id == user_id,
        GroupMember.joined_date <= today,
        GroupMember.left_date.is_(None),
    )

    return db.scalars(statement).first()


def _member_response(
    member: GroupMember,
    user: User | None,
) -> MemberResponse:
    """Build a response for either an account member or a guest."""
    return MemberResponse(
        id=member.id,
        group_id=member.group_id,
        user_id=member.user_id,
        name=user.name if user is not None else member.guest_name,
        email=user.email if user is not None else None,
        role=member.role,
        joined_date=member.joined_date,
        left_date=member.left_date,
        is_hidden=member.is_hidden,
        created_at=member.created_at,
    )


def _include_member_in_selected_expenses(
    db: Session,
    *,
    group_id: uuid.UUID,
    member: GroupMember,
    expense_ids: list[uuid.UUID],
) -> None:
    """Atomically add a new member to selected open simple expenses.

    Call only while holding the group row lock, in the membership transaction.
    """
    if not expense_ids:
        return

    from app.calculators.person_day import MembershipPeriod, calculate_person_day_split
    from app.models.expense import Expense
    from app.models.expense_contribution import ExpenseContribution
    from app.models.expense_item import ExpenseItem
    from app.models.expense_split import ExpenseSplit
    from app.models.settlement import Settlement
    from app.models.settlement_expense import SettlementExpense

    for expense_id in sorted(expense_ids):
        expense = db.scalar(select(Expense).where(Expense.id == expense_id, Expense.group_id == group_id))
        if expense is None:
            raise HTTPException(status_code=404, detail="A selected expense was not found in this group")
        closed = db.scalar(select(SettlementExpense.id).join(
            Settlement, Settlement.id == SettlementExpense.settlement_id,
        ).where(SettlementExpense.expense_id == expense.id, Settlement.status == "closed").limit(1))
        if closed is not None:
            raise HTTPException(status_code=409, detail="A selected expense is already completed")
        items = list(db.scalars(select(ExpenseItem).where(ExpenseItem.expense_id == expense.id)).all())
        contributions = list(db.scalars(select(ExpenseContribution).where(
            ExpenseContribution.expense_id == expense.id,
        )).all())
        if (len(items) != 1 or not contributions or items[0].split_method != "person_day"
                or items[0].period_start is None or items[0].period_end is None):
            raise HTTPException(status_code=400, detail="Only open simple expenses can be selected here; edit older expenses separately")
        item = items[0]
        if item.total_amount != expense.total_amount or sum((c.amount for c in contributions), Decimal("0")) != expense.total_amount:
            raise HTTPException(status_code=409, detail="A selected expense has inconsistent payment totals")
        if member.joined_date > item.period_end or (member.left_date is not None and member.left_date < item.period_start):
            raise HTTPException(status_code=400, detail="The person's stay dates must overlap each selected expense")
        current_splits = list(db.scalars(select(ExpenseSplit).where(ExpenseSplit.expense_item_id == item.id)).all())
        if not current_splits:
            raise HTTPException(status_code=409, detail="A selected expense has no existing participants")
        if sum((split.amount for split in current_splits), Decimal("0")) != item.total_amount:
            raise HTTPException(status_code=409, detail="A selected expense has inconsistent shares")
        split_ids = [split.member_id for split in current_splits]
        participants = list(db.scalars(select(GroupMember).where(
            GroupMember.group_id == group_id, GroupMember.id.in_(split_ids),
        )).all())
        if len(participants) != len(split_ids):
            raise HTTPException(status_code=409, detail="A selected expense has invalid participants")
        if member.user_id is not None and any(p.user_id == member.user_id for p in participants):
            raise HTTPException(status_code=409, detail="This account already participates in a selected expense")
        participants.append(member)
        periods = [MembershipPeriod(member_id=p.id, joined_date=p.joined_date, left_date=p.left_date) for p in participants]
        try:
            shares = calculate_person_day_split(item.total_amount, item.period_start, item.period_end, periods)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        db.execute(delete(ExpenseSplit).where(ExpenseSplit.expense_item_id == item.id))
        db.add_all([ExpenseSplit(expense_item_id=item.id, member_id=mid, amount=amount)
                    for mid, amount in shares.items()])
        expense.updated_at = datetime.now(timezone.utc)
        db.flush()


def add_member(
    db: Session,
    *,
    group_id: uuid.UUID,
    actor_id: uuid.UUID,
    member_data: MemberCreate,
) -> MemberResponse:
    """Add a registered user to a group."""
    today = _today()
    joined_date = member_data.joined_date or today
    if joined_date > today:
        raise HTTPException(status_code=400, detail="Joining date cannot be in the future")

    try:
        # Serialize membership changes for this group.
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

        actor_membership = _get_current_membership(
            db,
            group_id=group_id,
            user_id=actor_id,
            today=today,
        )

        if actor_membership is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Group not found",
            )

        if actor_membership.role not in ("owner", "admin"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only an owner or admin can add members",
            )

        if member_data.role == "admin" and actor_membership.role != "owner":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the owner can add an admin",
            )

        user_query = select(User)
        if member_data.user_id is not None:
            user_query = user_query.where(User.id == member_data.user_id)
        else:
            user_query = user_query.where(User.email == member_data.email)
        user = db.scalar(user_query)

        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Active user not found",
            )

        # The new membership has no leaving date, so any prior period
        # extending into or beyond its start overlaps.
        overlapping = db.scalar(
            select(GroupMember.id).where(
                GroupMember.group_id == group_id,
                GroupMember.user_id == user.id,
                or_(
                    GroupMember.left_date.is_(None),
                    GroupMember.left_date >= joined_date,
                ),
            )
        )

        if overlapping is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="User already has an overlapping membership",
            )

        member = GroupMember(
            group_id=group_id,
            user_id=user.id,
            role=member_data.role,
            joined_date=joined_date,
        )

        db.add(member)
        db.flush()
        db.refresh(member)
        _include_member_in_selected_expenses(db, group_id=group_id, member=member,
                                             expense_ids=member_data.expense_ids)

        result = _member_response(member, user)

        db.commit()
        return result

    except IntegrityError as exc:
        db.rollback()

        constraint_name = getattr(
            getattr(exc.orig, "diag", None),
            "constraint_name",
            None,
        )

        if constraint_name == "uq_group_members_open_membership":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="User already has an open membership",
            ) from exc

        raise

    except Exception:
        db.rollback()
        raise



def list_available_users(
    db: Session,
    *,
    group_id: uuid.UUID,
    actor_id: uuid.UUID,
    limit: int,
    offset: int,
) -> list[User]:
    """List active accounts not already in this group, for its owner/admin."""
    actor = _get_current_membership(db, group_id=group_id, user_id=actor_id, today=_today())
    if actor is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group not found")
    if actor.role not in ("owner", "admin"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only an owner or admin can add members")

    already_member = select(GroupMember.id).where(
        GroupMember.group_id == group_id,
        GroupMember.user_id == User.id,
        GroupMember.left_date.is_(None),
    ).exists()
    statement = (select(User).where(User.is_active.is_(True), ~already_member)
                 .order_by(User.name.asc(), User.id.asc()).offset(offset).limit(limit))
    return list(db.scalars(statement).all())


def list_members(
    db: Session,
    *,
    group_id: uuid.UUID,
    actor_id: uuid.UUID,
) -> list[MemberResponse]:
    """List membership records for a group the user belongs to."""
    today = _today()

    actor_membership = _get_current_membership(
        db,
        group_id=group_id,
        user_id=actor_id,
        today=today,
    )

    if actor_membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )

    statement = (
        select(GroupMember, User)
        .outerjoin(User, User.id == GroupMember.user_id)
        .where(GroupMember.group_id == group_id)
        .order_by(GroupMember.joined_date, GroupMember.created_at)
    )

    return [
        _member_response(member, user)
        for member, user in db.execute(statement).all()
    ]


def set_past_guest_visibility(
    db: Session,
    *,
    group_id: uuid.UUID,
    member_id: uuid.UUID,
    actor_id: uuid.UUID,
    is_hidden: bool,
) -> MemberResponse:
    """Hide/restore a past guest in People without deleting financial records."""
    try:
        group = db.scalar(select(Group).where(Group.id == group_id).with_for_update())
        actor = _get_current_membership(db, group_id=group_id, user_id=actor_id, today=_today())
        if group is None or actor is None:
            raise HTTPException(status_code=404, detail="Group not found")
        if actor.role not in ("owner", "admin"):
            raise HTTPException(status_code=403, detail="Only an owner or admin can hide past guests")
        member = db.scalar(select(GroupMember).where(
            GroupMember.id == member_id, GroupMember.group_id == group_id,
        ))
        if member is None:
            raise HTTPException(status_code=404, detail="Member not found")
        if member.user_id is not None or member.left_date is None:
            raise HTTPException(status_code=400, detail="Only a past guest can be hidden or restored")
        member.is_hidden = is_hidden
        db.flush()
        result = _member_response(member, None)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise


def update_member_role(
    db: Session,
    *,
    group_id: uuid.UUID,
    member_id: uuid.UUID,
    actor_id: uuid.UUID,
    role_data: MemberRoleUpdate,
) -> MemberResponse:
    """Allow the group owner to change a member's role."""
    today = _today()

    try:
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

        actor_membership = _get_current_membership(
            db,
            group_id=group_id,
            user_id=actor_id,
            today=today,
        )

        if actor_membership is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Group not found",
            )

        if actor_membership.role != "owner" or group.owner_id != actor_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the group owner can change roles",
            )

        member = db.scalar(
            select(GroupMember).where(
                GroupMember.id == member_id,
                GroupMember.group_id == group_id,
            )
        )

        if (
            member is None
            or member.joined_date > today
            or member.left_date is not None
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Active member not found",
            )

        if member.role == "owner":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The owner's role cannot be changed",
            )

        user = db.get(User, member.user_id) if member.user_id is not None else None
        if member.user_id is None and role_data.role == "admin":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="A guest without an account cannot be an admin",
            )
        member.role = role_data.role
        db.flush()

        result = _member_response(member, user)

        db.commit()
        return result

    except Exception:
        db.rollback()
        raise

def end_membership(
    db: Session,
    *,
    group_id: uuid.UUID,
    member_id: uuid.UUID,
    actor_id: uuid.UUID,
) -> MemberResponse:
    """End a membership immediately while preserving its history."""
    today = _today()

    try:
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

        actor_membership = _get_current_membership(
            db,
            group_id=group_id,
            user_id=actor_id,
            today=today,
        )

        if actor_membership is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Group not found",
            )

        member = db.scalar(
            select(GroupMember).where(
                GroupMember.id == member_id,
                GroupMember.group_id == group_id,
                GroupMember.joined_date <= today,
                GroupMember.left_date.is_(None),
            )
        )

        if member is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Active member not found",
            )

        if member.role == "owner":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="The owner cannot leave without transferring ownership",
            )

        is_self = member.user_id == actor_id

        if not is_self:
            if actor_membership.role not in ("owner", "admin"):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You cannot remove this member",
                )

            if member.role == "admin" and actor_membership.role != "owner":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only the owner can remove an admin",
                )

        user = db.get(User, member.user_id) if member.user_id is not None else None

        member.left_date = today
        db.flush()

        result = _member_response(member, user)

        db.commit()
        return result

    except Exception:
        db.rollback()
        raise


def add_guest_member(
    db: Session,
    *,
    group_id: uuid.UUID,
    actor_id: uuid.UUID,
    guest_data: GuestMemberCreate,
) -> MemberResponse:
    """Add a roommate by name without creating a user account."""
    today = _today()

    if guest_data.joined_date > today:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Joining date cannot be in the future",
        )

    if guest_data.left_date is not None and guest_data.left_date > today:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Leaving date cannot be in the future",
        )

    try:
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

        actor = _get_current_membership(
            db,
            group_id=group_id,
            user_id=actor_id,
            today=today,
        )

        if actor is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Group not found",
            )

        if actor.role not in ("owner", "admin"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only an owner or admin can add members",
            )

        member = GroupMember(
            group_id=group_id,
            user_id=None,
            guest_name=guest_data.name,
            role="member",
            joined_date=guest_data.joined_date,
            left_date=guest_data.left_date,
        )

        db.add(member)
        db.flush()
        db.refresh(member)
        _include_member_in_selected_expenses(db, group_id=group_id, member=member,
                                             expense_ids=guest_data.expense_ids)

        result = _member_response(member, None)

        db.commit()
        return result

    except Exception:
        db.rollback()
        raise


def update_member_dates(db: Session, *, group_id: uuid.UUID, member_id: uuid.UUID,
                        actor_id: uuid.UUID, dates: MemberDatesUpdate) -> MemberResponse:
    """Correct dates only before this membership is used in financial records."""
    from app.models.expense import Expense
    from app.models.expense_split import ExpenseSplit
    from app.models.expense_contribution import ExpenseContribution
    from app.models.payment import Payment
    from app.models.settlement_balance import SettlementBalance

    today = _today()
    if dates.joined_date > today or (dates.left_date is not None and dates.left_date > today):
        raise HTTPException(status_code=400, detail="Membership dates cannot be in the future")
    try:
        group = db.scalar(select(Group).where(Group.id == group_id).with_for_update())
        actor = _get_current_membership(db, group_id=group_id, user_id=actor_id, today=today)
        if group is None or actor is None:
            raise HTTPException(status_code=404, detail="Group not found")
        if actor.role not in ("owner", "admin"):
            raise HTTPException(status_code=403, detail="Only an owner or admin can change membership dates")
        member = db.scalar(select(GroupMember).where(GroupMember.id == member_id, GroupMember.group_id == group_id))
        if member is None:
            raise HTTPException(status_code=404, detail="Member not found")
        if actor.role != "owner" and member.role in ("owner", "admin"):
            raise HTTPException(status_code=403, detail="Only the owner can change owner or admin dates")
        if member.role == "owner" and dates.left_date is not None:
            raise HTTPException(status_code=400, detail="The owner cannot leave without transferring ownership")
        # Changing dates could make already calculated shares misleading.
        used = (
            db.scalar(select(Expense.id).where(Expense.paid_by_member_id == member_id).limit(1)) is not None
            or db.scalar(select(ExpenseSplit.id).where(ExpenseSplit.member_id == member_id).limit(1)) is not None
            or db.scalar(select(ExpenseContribution.id).where(ExpenseContribution.member_id == member_id).limit(1)) is not None
            or db.scalar(select(Payment.id).where(or_(Payment.payer_member_id == member_id,
                                                       Payment.receiver_member_id == member_id)).limit(1)) is not None
            or db.scalar(select(SettlementBalance.id).where(SettlementBalance.member_id == member_id).limit(1)) is not None
        )
        if used:
            raise HTTPException(status_code=409, detail="Dates cannot be changed after this membership is used in financial records")
        if member.user_id is not None:
            overlap = select(GroupMember.id).where(
                GroupMember.group_id == group_id, GroupMember.user_id == member.user_id,
                GroupMember.id != member_id,
                or_(GroupMember.left_date.is_(None), GroupMember.left_date >= dates.joined_date),
            )
            if dates.left_date is not None:
                overlap = overlap.where(GroupMember.joined_date <= dates.left_date)
            if db.scalar(overlap.limit(1)) is not None:
                raise HTTPException(status_code=409, detail="Membership dates overlap another period")
        member.joined_date = dates.joined_date
        member.left_date = dates.left_date
        # A guest reactivated by a date correction must become visible again.
        if dates.left_date is None:
            member.is_hidden = False
        db.flush()
        user = db.get(User, member.user_id) if member.user_id is not None else None
        result = _member_response(member, user)
        db.commit()
        return result
    except Exception:
        db.rollback()
        raise
