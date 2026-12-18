import uuid
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings


password_hasher = PasswordHash.recommended()
JWT_ALGORITHM = "HS256"


def hash_password(password: str) -> str:
    """Create a secure hash for a plain-text password."""
    return password_hasher.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Check whether a plain-text password matches a stored hash."""
    return password_hasher.verify(plain_password, password_hash)


def create_access_token(user_id: uuid.UUID, session_id: uuid.UUID) -> str:
    """Create a short-lived access token for a user session."""
    settings = get_settings()
    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(user_id),
        "sid": str(session_id),
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }

    return jwt.encode(
        payload,
        settings.secret_key,
        algorithm=JWT_ALGORITHM,
    )


def decode_access_token(token: str) -> tuple[uuid.UUID, uuid.UUID]:
    """Validate an access token and return its user and session IDs."""
    settings = get_settings()

    try:
        payload = jwt.decode(
            token,
            settings.secret_key,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "sid", "type", "iat", "exp"]},
        )

        if payload["type"] != "access":
            raise ValueError("Invalid token type")

        user_id = uuid.UUID(payload["sub"])
        session_id = uuid.UUID(payload["sid"])

        return user_id, session_id

    except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Invalid or expired access token") from exc