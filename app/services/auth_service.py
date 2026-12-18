import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.models.user import User
from app.repositories.session_repository import (
    create_session,
    get_session_by_token_hash,
)
from app.repositories.user_repository import (
    create_user,
    get_user_by_email,
)
from app.schemas.user import UserCreate


# Used when an email is not found so the login path still performs
# a password hash verification.
_DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(32))


class EmailAlreadyRegisteredError(Exception):
    """Raised when an account already uses the given email."""


class InvalidCredentialsError(Exception):
    """Raised when login credentials are invalid."""


def register_user(db: Session, user_data: UserCreate) -> User:
    """Register a user and commit the database transaction."""
    existing_user = get_user_by_email(db, user_data.email)

    if existing_user is not None:
        raise EmailAlreadyRegisteredError("Email is already registered")

    password_hash = hash_password(user_data.password)

    try:
        user = create_user(
            db,
            name=user_data.name,
            email=user_data.email,
            password_hash=password_hash,
        )

        db.commit()
        db.refresh(user)

        return user

    except IntegrityError as exc:
        db.rollback()

        constraint_name = getattr(
            getattr(exc.orig, "diag", None),
            "constraint_name",
            None,
        )

        if constraint_name == "ix_users_email":
            raise EmailAlreadyRegisteredError(
                "Email is already registered"
            ) from exc

        raise

    except Exception:
        db.rollback()
        raise


def login_user(
    db: Session,
    *,
    email: str,
    password: str,
) -> tuple[str, str]:
    """
    Authenticate a user and create a login session.

    Returns:
        A tuple containing the access token and raw session token.
    """
    user = get_user_by_email(db, email)

    password_hash = user.password_hash if user else _DUMMY_PASSWORD_HASH
    password_matches = verify_password(password, password_hash)

    if user is None or not password_matches or not user.is_active:
        raise InvalidCredentialsError("Invalid email or password")

    settings = get_settings()

    # The raw token will go to the browser. Only its hash is stored.
    session_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(session_token.encode("utf-8")).hexdigest()

    expires_at = datetime.now(timezone.utc) + timedelta(
        days=settings.refresh_token_expire_days
    )

    try:
        user_session = create_session(
            db,
            user_id=user.id,
            token_hash=token_hash,
            expires_at=expires_at,
        )

        access_token = create_access_token(
            user_id=user.id,
            session_id=user_session.id,
        )

        db.commit()

        return access_token, session_token

    except Exception:
        db.rollback()
        raise

class InvalidSessionError(Exception):
    """Raised when a login session is invalid, expired, or revoked."""


def refresh_access_token(db: Session, session_token: str) -> str:
    """Create a new access token for an active login session."""
    token_hash = hashlib.sha256(
        session_token.encode("utf-8")
    ).hexdigest()

    user_session = get_session_by_token_hash(db, token_hash)
    now = datetime.now(timezone.utc)
    expires_at = user_session.expires_at if user_session is not None else None
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if (
        user_session is None
        or user_session.revoked_at is not None
        or expires_at <= now
    ):
        raise InvalidSessionError("Invalid or expired session")

    user = db.get(User, user_session.user_id)

    if user is None or not user.is_active:
        raise InvalidSessionError("Invalid or expired session")

    return create_access_token(
        user_id=user.id,
        session_id=user_session.id,
    )

def logout_user(db: Session, session_token: str) -> None:
    """Revoke a login session if it exists."""
    token_hash = hashlib.sha256(
        session_token.encode("utf-8")
    ).hexdigest()

    try:
        user_session = get_session_by_token_hash(
            db,
            token_hash,
            for_update=True,
        )

        if user_session is not None and user_session.revoked_at is None:
            user_session.revoked_at = datetime.now(timezone.utc)

        db.commit()

    except Exception:
        db.rollback()
        raise
