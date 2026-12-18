import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)


ItemName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=150),
]

ExpenseTitle = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=150),
]

CategoryName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=50),
]


class SplitAllocationInput(BaseModel):
    """Custom amount or percentage for one member."""

    member_id: uuid.UUID

    value: Decimal = Field(
        ge=0,
        max_digits=12,
        decimal_places=2,
        allow_inf_nan=False,
    )


class ExpenseItemCreate(BaseModel):
    """One item and the members who share its cost."""

    name: ItemName
    category: CategoryName = "other"

    quantity: Decimal = Field(
        gt=0,
        max_digits=12,
        decimal_places=3,
        allow_inf_nan=False,
    )

    unit_price: Decimal = Field(
        gt=0,
        max_digits=12,
        decimal_places=2,
        allow_inf_nan=False,
    )

    split_method: Literal[
        "equal",
        "custom",
        "percentage",
        "person_day",
    ] = "equal"

    member_ids: list[uuid.UUID] = Field(
        min_length=1,
        max_length=100,
    )

    allocations: list[SplitAllocationInput] | None = Field(
        default=None,
        max_length=100,
    )

    period_start: date | None = None
    period_end: date | None = None

    @field_validator("member_ids")
    @classmethod
    def validate_member_ids(
        cls,
        member_ids: list[uuid.UUID],
    ) -> list[uuid.UUID]:
        if len(member_ids) != len(set(member_ids)):
            raise ValueError("Duplicate members are not allowed for an item")

        return member_ids

    @model_validator(mode="after")
    def validate_split_details(self):
        if self.split_method == "person_day":
            if self.period_start is None or self.period_end is None:
                raise ValueError(
                    "Period start and end are required for person-day splits"
                )

            if self.period_end < self.period_start:
                raise ValueError(
                    "Period end cannot be before period start"
                )

            if self.allocations:
                raise ValueError(
                    "Allocations are calculated for person-day splits"
                )

            return self

        if self.period_start is not None or self.period_end is not None:
            raise ValueError(
                "Period dates are only supported for person-day splits"
            )

        if self.split_method == "equal":
            if self.allocations:
                raise ValueError(
                    "Allocations are not required for an equal split"
                )

            return self

        if not self.allocations:
            raise ValueError(
                "Allocations are required for custom and percentage splits"
            )

        allocation_ids = [
            allocation.member_id
            for allocation in self.allocations
        ]

        if len(allocation_ids) != len(set(allocation_ids)):
            raise ValueError("Duplicate allocation members are not allowed")

        if set(allocation_ids) != set(self.member_ids):
            raise ValueError(
                "Allocations must contain exactly the selected members"
            )

        return self

class ExpenseCreate(BaseModel):
    """Data required to create an expense with one or more items."""

    title: ExpenseTitle

    description: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=2000),
    ] | None = None

    expense_date: date
    paid_by_member_id: uuid.UUID

    items: list[ExpenseItemCreate] = Field(
        min_length=1,
        max_length=100,
    )


class ExpenseSplitResponse(BaseModel):
    member_id: uuid.UUID
    amount: Decimal


class ExpenseItemResponse(BaseModel):
    id: uuid.UUID
    name: str
    category: str
    quantity: Decimal
    unit_price: Decimal
    total_amount: Decimal
    split_method: str
    period_start: date | None = None
    period_end: date | None = None
    splits: list[ExpenseSplitResponse]


class ExpenseResponse(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    paid_by_member_id: uuid.UUID
    created_by_user_id: uuid.UUID
    title: str
    description: str | None
    expense_date: date
    total_amount: Decimal
    created_at: datetime
    updated_at: datetime
    items: list[ExpenseItemResponse]
    is_completed: bool = False
    contributions: list[ExpenseSplitResponse] = Field(default_factory=list)


class ContributionInput(BaseModel):
    member_id: uuid.UUID
    amount: Decimal = Field(ge=0, max_digits=12, decimal_places=2, allow_inf_nan=False)


class SimpleExpenseCreate(BaseModel):
    title: ExpenseTitle
    expense_date: date
    period_start: date
    period_end: date
    member_ids: list[uuid.UUID] = Field(min_length=1, max_length=100)
    contributions: list[ContributionInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_members(self):
        if self.period_start > self.period_end or self.period_end > self.expense_date:
            raise ValueError("The expense period must end on or before the expense date")
        if len(self.member_ids) != len(set(self.member_ids)):
            raise ValueError("Duplicate participants are not allowed")
        ids = [c.member_id for c in self.contributions]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate contributions are not allowed")
        return self


class ContributionUpdate(BaseModel):
    contributions: list[ContributionInput] = Field(min_length=1, max_length=100)
    title: ExpenseTitle | None = None
    period_start: date | None = None
    period_end: date | None = None
    member_ids: list[uuid.UUID] | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_members(self):
        ids = [c.member_id for c in self.contributions]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate contributions are not allowed")
        fields = (self.title, self.period_start, self.period_end, self.member_ids)
        if any(value is not None for value in fields) and any(value is None for value in fields):
            raise ValueError("Title, dates and people must be provided together")
        if self.period_start is not None and self.period_start > self.period_end:
            raise ValueError("The end date must be on or after the start date")
        if self.member_ids is not None and len(self.member_ids) != len(set(self.member_ids)):
            raise ValueError("Duplicate participants are not allowed")
        return self
