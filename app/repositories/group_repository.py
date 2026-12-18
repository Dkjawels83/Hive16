import uuid
from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.group import Group
from app.models.group_member import GroupMember


def create_group(
    db: Session,
    *,
    name: str,
    description: str | None,
    owner_id: uuid.UUID,
) -> Group:
    """Add a group to the current database transaction."""
    group = Group(
        name=name,
        description=description,
        owner_id=owner_id,
    )

    db.add(group)
    db.flush()

    return group


def add_group_owner(
    db: Session,
    *,
    group_id: uuid.UUID,
    user_id: uuid.UUID,
    joined_date: date,
) -> GroupMember:
    """Add the group creator as an owner member."""
    member = GroupMember(
        group_id=group_id,
        user_id=user_id,
        role="owner",
        joined_date=joined_date,
    )

    db.add(member)
    db.flush()

    return member


def list_user_groups(
    db: Session,
    *,
    user_id: uuid.UUID,
    on_date: date,
) -> list[Group]:
    """List groups where the user is a member on the given date."""
    statement = (
        select(Group)
        .join(GroupMember, GroupMember.group_id == Group.id)
        .where(
            GroupMember.user_id == user_id,
            GroupMember.joined_date <= on_date,
            GroupMember.left_date.is_(None),
        )
        .distinct()
        .order_by(Group.created_at.desc())
    )

    return list(db.scalars(statement).all())