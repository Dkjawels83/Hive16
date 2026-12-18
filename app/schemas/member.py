import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, field_validator, model_validator,Field


class MemberCreate(BaseModel):
    """Details needed to add a registered user to a group."""

    email: EmailStr
    role: Literal["admin", "member"] = "member"
    joined_date: date | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return value.lower()


class MemberResponse(BaseModel):
    """Membership details for a registered user or guest."""

    id: uuid.UUID
    group_id: uuid.UUID
    user_id: uuid.UUID | None
    name: str
    email: EmailStr | None
    role: str
    joined_date: date
    left_date: date | None
    created_at: datetime

class MemberRoleUpdate(BaseModel):
    """New role for a group member."""

    role: Literal["admin", "member"]

class GuestMemberCreate(BaseModel):
    """A roommate who does not have a login account."""

    name: str = Field(min_length=1, max_length=100)
    joined_date: date
    left_date: date | None = None

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Name cannot be empty")

        return value

    @model_validator(mode="after")
    def validate_dates(self):
        if self.left_date is not None and self.left_date < self.joined_date:
            raise ValueError("Leaving date cannot be before joining date")

        return self


class MemberDatesUpdate(BaseModel):
    joined_date: date
    left_date: date | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.left_date is not None and self.left_date < self.joined_date:
            raise ValueError("Leaving date cannot be before joining date")
        return self
