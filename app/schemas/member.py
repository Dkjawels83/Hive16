import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, field_validator, model_validator,Field


class MemberCreate(BaseModel):
    """Details needed to add a registered user to a group."""

    email: EmailStr | None = None
    user_id: uuid.UUID | None = None
    expense_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    role: Literal["admin", "member"] = "member"
    joined_date: date | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr | None) -> str | None:
        return value.lower() if value is not None else None

    @field_validator("expense_ids")
    @classmethod
    def unique_expenses(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(value) != len(set(value)):
            raise ValueError("Duplicate expenses are not allowed")
        return value

    @model_validator(mode="after")
    def exactly_one_identifier(self):
        if (self.email is None) == (self.user_id is None):
            raise ValueError("Provide either user_id or email")
        return self


class MemberCandidate(BaseModel):
    """Minimal account details for the group owner/admin dropdown."""

    id: uuid.UUID
    name: str

    model_config = {"from_attributes": True}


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
    is_hidden: bool = False
    created_at: datetime

class MemberRoleUpdate(BaseModel):
    """New role for a group member."""

    role: Literal["admin", "member"]

class GuestMemberCreate(BaseModel):
    """A roommate who does not have a login account."""

    name: str = Field(min_length=1, max_length=100)
    expense_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    joined_date: date
    left_date: date | None = None

    @field_validator("expense_ids")
    @classmethod
    def unique_expenses(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        if len(value) != len(set(value)):
            raise ValueError("Duplicate expenses are not allowed")
        return value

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


class MemberVisibilityUpdate(BaseModel):
    """Whether a past guest is hidden from the People screen."""

    is_hidden: bool
