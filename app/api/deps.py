from datetime import datetime, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.user import User
from app.repositories.session_repository import get_session_by_id


bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Return the active user for a valid access token and session."""
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None:
        raise unauthorized

    try:
        user_id, session_id = decode_access_token(credentials.credentials)
    except ValueError as exc:
        raise unauthorized from exc

    user_session = get_session_by_id(db, session_id)
    now = datetime.now(timezone.utc)

    # PostgreSQL returns an aware timestamp. Some test databases return UTC
    # as a naive datetime; interpret it consistently rather than crashing.
    expires_at = user_session.expires_at if user_session is not None else None
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if (
        user_session is None
        or user_session.user_id != user_id
        or user_session.revoked_at is not None
        or expires_at <= now
    ):
        raise unauthorized

    user = db.get(User, user_id)

    if user is None or not user.is_active:
        raise unauthorized

    return user
