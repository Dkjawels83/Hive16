import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.group import GroupCreate, GroupResponse, GroupUpdate
from app.schemas.member import (
    GuestMemberCreate,
    MemberCreate,
    MemberCandidate,
    MemberResponse,
    MemberRoleUpdate,
    MemberVisibilityUpdate,
    MemberDatesUpdate,
)
from app.services.group_service import (
    create_user_group,
    get_user_groups,
    get_user_group,
    update_group,
)
from app.services.member_service import (
    add_member,
    end_membership,
    list_members,
    list_available_users,
    set_past_guest_visibility,
    update_member_role,
    add_guest_member,
    update_member_dates,
)
from app.schemas.settlement import MemberBalanceResponse
from app.services.settlement_service import get_group_balances

router = APIRouter(
    prefix="/groups",
    tags=["Groups"],
)


@router.post(
    "",
    response_model=GroupResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_group(
    group_data: GroupCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a household group for the logged-in user."""
    return create_user_group(
        db,
        user_id=current_user.id,
        group_data=group_data,
    )


@router.get(
    "",
    response_model=list[GroupResponse],
)
def list_groups(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List groups where the logged-in user is currently a member."""
    return get_user_groups(
        db,
        user_id=current_user.id,
    )


@router.get("/{group_id}", response_model=GroupResponse)
def get_group(group_id: uuid.UUID, db: Session = Depends(get_db),
              current_user: User = Depends(get_current_user)):
    """Return a group accessible to the current member."""
    return get_user_group(db, group_id=group_id, user_id=current_user.id)


@router.get("/{group_id}/available-users", response_model=list[MemberCandidate])
def available_users(
    group_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Show registered accounts the group owner/admin can add."""
    return list_available_users(db, group_id=group_id, actor_id=current_user.id,
                                limit=limit, offset=offset)


@router.post(
    "/{group_id}/members",
    response_model=MemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_group_member(
    group_id: uuid.UUID,
    member_data: MemberCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Add a registered user to a group."""
    return add_member(
        db,
        group_id=group_id,
        actor_id=current_user.id,
        member_data=member_data,
    )


@router.get(
    "/{group_id}/members",
    response_model=list[MemberResponse],
)
def list_group_members(
    group_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List the group's current and historical membership records."""
    return list_members(
        db,
        group_id=group_id,
        actor_id=current_user.id,
    )


@router.patch("/{group_id}/members/{member_id}/visibility", response_model=MemberResponse)
def change_past_guest_visibility(
    group_id: uuid.UUID,
    member_id: uuid.UUID,
    visibility: MemberVisibilityUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Hide or restore a past guest on the People screen."""
    return set_past_guest_visibility(db, group_id=group_id, member_id=member_id,
                                     actor_id=current_user.id, is_hidden=visibility.is_hidden)


@router.patch(
    "/{group_id}/members/{member_id}/role",
    response_model=MemberResponse,
)
def change_group_member_role(
    group_id: uuid.UUID,
    member_id: uuid.UUID,
    role_data: MemberRoleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Allow the group owner to change a member's role."""
    return update_member_role(
        db,
        group_id=group_id,
        member_id=member_id,
        actor_id=current_user.id,
        role_data=role_data,
    )


@router.post(
    "/{group_id}/members/{member_id}/leave",
    response_model=MemberResponse,
)
def leave_group(
    group_id: uuid.UUID,
    member_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Leave a group or remove a member, subject to permissions."""
    return end_membership(
        db,
        group_id=group_id,
        member_id=member_id,
        actor_id=current_user.id,
    )


@router.put(
    "/{group_id}",
    response_model=GroupResponse,
)
def edit_group(
    group_id: uuid.UUID,
    group_data: GroupUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update a group's name and description."""
    return update_group(
        db,
        group_id=group_id,
        user_id=current_user.id,
        group_data=group_data,
    )

@router.get(
    "/{group_id}/balances",
    response_model=list[MemberBalanceResponse],
)
def group_balances(
    group_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Show what each group member owes or should receive."""
    return get_group_balances(
        db,
        group_id=group_id,
        user_id=current_user.id,
    )


@router.post(
    "/{group_id}/guests",
    response_model=MemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_group_guest(
    group_id: uuid.UUID,
    guest_data: GuestMemberCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Add a roommate without requiring a login account."""
    return add_guest_member(
        db,
        group_id=group_id,
        actor_id=current_user.id,
        guest_data=guest_data,
    )


@router.put("/{group_id}/members/{member_id}/dates", response_model=MemberResponse)
def change_member_dates(group_id: uuid.UUID, member_id: uuid.UUID, dates: MemberDatesUpdate,
                        db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Correct a member's dates before they are used in financial records."""
    return update_member_dates(db, group_id=group_id, member_id=member_id, actor_id=current_user.id, dates=dates)
