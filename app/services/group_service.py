import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from sqlalchemy import select

from app.models.group_member import GroupMember
from app.schemas.group import GroupUpdate
from app.models.group import Group
from app.repositories.group_repository import (
    add_group_owner,
    create_group,
    list_user_groups,
)
from app.schemas.group import GroupCreate


IST = ZoneInfo("Asia/Kolkata")


def create_user_group(
    db: Session,
    *,
    user_id: uuid.UUID,
    group_data: GroupCreate,
) -> Group:
    """Create a group and its owner membership in one transaction."""
    today = datetime.now(IST).date()

    try:
        group = create_group(
            db,
            name=group_data.name,
            description=group_data.description,
            owner_id=user_id,
        )

        add_group_owner(
            db,
            group_id=group.id,
            user_id=user_id,
            joined_date=today,
        )

        db.commit()
        db.refresh(group)

        return group

    except Exception:
        db.rollback()
        raise


def get_user_groups(
    db: Session,
    *,
    user_id: uuid.UUID,
) -> list[Group]:
    """Return groups where the user is currently a member."""
    today = datetime.now(IST).date()

    return list_user_groups(
        db,
        user_id=user_id,
        on_date=today,
    )


def get_user_group(db: Session, *, group_id: uuid.UUID, user_id: uuid.UUID) -> Group:
    today = datetime.now(IST).date()
    group = db.scalar(select(Group).join(GroupMember, GroupMember.group_id == Group.id).where(
        Group.id == group_id, GroupMember.user_id == user_id,
        GroupMember.joined_date <= today, GroupMember.left_date.is_(None),
    ).limit(1))
    if group is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group not found")
    return group

def update_group(
    db: Session,
    *,
    group_id: uuid.UUID,
    user_id: uuid.UUID,
    group_data: GroupUpdate,
) -> Group:
    """Update a group if the user is its owner or an admin."""
    today = datetime.now(IST).date()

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

        membership = db.scalar(
            select(GroupMember).where(
                GroupMember.group_id == group_id,
                GroupMember.user_id == user_id,
                GroupMember.joined_date <= today,
                GroupMember.left_date.is_(None),
            )
        )

        if membership is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Group not found",
            )

        if membership.role not in ("owner", "admin"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only an owner or admin can update the group",
            )

        group.name = group_data.name
        group.description = group_data.description

        db.commit()
        db.refresh(group)

        return group

    except Exception:
        db.rollback()
        raise
