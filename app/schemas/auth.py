from typing import Annotated, Literal

from pydantic import BaseModel, EmailStr, StringConstraints, field_validator


class LoginRequest(BaseModel):
    """Credentials submitted when a user logs in."""

    email: EmailStr

    password: Annotated[
        str,
        StringConstraints(min_length=1, max_length=128),
    ]

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return value.lower()


class AccessTokenResponse(BaseModel):
    """Short-lived access token returned after login or refresh."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int