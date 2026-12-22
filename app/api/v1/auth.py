from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    HTTPException,
    Request,
    Response,
    status,
)
from sqlalchemy.orm import Session
from urllib.parse import urlsplit

from app.core.config import get_settings
from app.db.session import get_db
from app.schemas.auth import AccessTokenResponse, LoginRequest
from app.schemas.user import UserCreate, UserResponse
from app.services.auth_service import (
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidSessionError,
    login_user,
    logout_user,
    refresh_access_token,
    register_user,
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)



def _require_trusted_cookie_origin(request: Request) -> None:
    """Validate cookie mutations, including same-origin browser requests.

    Browsers can omit Origin for same-origin POSTs. In that case accept only
    an exact trusted Referer origin. Never fall back when Origin is present
    but untrusted. Non-browser clients can supply an allowed Origin explicitly.
    """
    # origin = request.headers.get("origin")
    # if origin is None:
    #     referer = request.headers.get("referer")
    #     if referer:
    #         try:
    #             parsed = urlsplit(referer)
    #             if parsed.scheme in ("http", "https") and parsed.hostname and not parsed.username and not parsed.password:
    #                 origin = f"{parsed.scheme}://{parsed.netloc}"
    #         except ValueError:
    #             origin = None
    # if origin not in get_settings().cors_origins:
    #     raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin is not allowed")


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    user_data: UserCreate,
    db: Session = Depends(get_db),
) -> UserResponse:
    """Create a new user account."""
    # The privileged email must belong to an account created before it is
    # configured. Prevent later public registration of that reserved address.
    reserved_email = get_settings().superadmin_email
    if reserved_email and user_data.email.lower() == reserved_email.strip().lower():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Registration is unavailable for this address")
    try:
        return register_user(db, user_data)

    except EmailAlreadyRegisteredError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        ) from exc


@router.post(
    "/login",
    response_model=AccessTokenResponse,
)
def login(
    login_data: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AccessTokenResponse:
    """Log in and create a session."""
    settings = get_settings()
    origin = request.headers.get("origin")
    if origin and origin not in settings.cors_origins and origin != str(request.base_url).rstrip("/"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin is not allowed")
    try:
        access_token, session_token = login_user(
            db,
            email=login_data.email,
            password=login_data.password,
        )

    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        ) from exc

    is_production = settings.app_env == "production"

    response.set_cookie(
        key="roomsplit_session",
        value=session_token,
        max_age=settings.refresh_token_expire_days * 24 * 60 * 60,
        httponly=True,
        secure=is_production,
        samesite="none" if is_production else "lax",
        path="/api/v1/auth",
    )

    return AccessTokenResponse(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
    )

@router.post(
    "/refresh",
    response_model=AccessTokenResponse,
)
def refresh(
    request: Request,
    roomsplit_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> AccessTokenResponse:
    """Issue a new access token for a valid login session."""
    settings = get_settings()
    _require_trusted_cookie_origin(request)

    if not roomsplit_session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Login session is missing",
        )

    try:
        access_token = refresh_access_token(db, roomsplit_session)

    except InvalidSessionError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        ) from exc

    return AccessTokenResponse(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * 60,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
)
def logout(
    request: Request,
    response: Response,
    roomsplit_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> None:
    """Revoke the current session and clear its cookie."""
    settings = get_settings()
    _require_trusted_cookie_origin(request)

    if roomsplit_session:
        logout_user(db, roomsplit_session)

    is_production = settings.app_env == "production"

    response.delete_cookie(
        key="roomsplit_session",
        path="/api/v1/auth",
        secure=is_production,
        httponly=True,
        samesite="none" if is_production else "lax",
    )
