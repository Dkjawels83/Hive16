import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user_session import UserSession


def create_session(
    db: Session,
    *,
    user_id: uuid.UUID,
    token_hash: str,
    expires_at: datetime,
) -> UserSession:
    """Add a login session to the current transaction."""
    user_session = UserSession(
        user_id=user_id,
        token_hash=token_hash,
        expires_at=expires_at,
    )

    db.add(user_session)
    db.flush()

    return user_session


def get_session_by_id(
    db: Session,
    session_id: uuid.UUID,
) -> UserSession | None:
    """Find a session by its ID."""
    return db.get(UserSession, session_id)


def get_session_by_token_hash(
    db: Session,
    token_hash: str,
    *,
    for_update: bool = False,
) -> UserSession | None:
    """Find a session using its stored token hash."""
    statement = select(UserSession).where(
        UserSession.token_hash == token_hash
    )

    if for_update:
        statement = statement.with_for_update()

    return db.scalar(statement)