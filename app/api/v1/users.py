from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.user import UserResponse

router = APIRouter(prefix="/users", tags=["Users"])


class CurrentUserResponse(UserResponse):
    is_superadmin: bool = False


def is_superadmin(user: User) -> bool:
    configured = get_settings().superadmin_email
    return bool(configured and user.email.strip().lower() == configured.strip().lower())


@router.get("/me", response_model=CurrentUserResponse)
def read_current_user(current_user: User = Depends(get_current_user)) -> CurrentUserResponse:
    """Return the authenticated user's profile and superadmin status."""
    return CurrentUserResponse.model_validate(current_user).model_copy(
        update={"is_superadmin": is_superadmin(current_user)}
    )


@router.get("", response_model=list[UserResponse])
def list_registered_users(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[User]:
    """List registered users. Only the configured superadmin may call this."""
    if not is_superadmin(current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Superadmin access required")
    return list(db.scalars(select(User).order_by(User.created_at.desc(), User.id.desc())
                           .offset(offset).limit(limit)).all())
