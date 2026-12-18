import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing import Annotated


class PaymentCreate(BaseModel):
    receiver_member_id: uuid.UUID

    amount: Decimal = Field(
        gt=0,
        max_digits=12,
        decimal_places=2,
        allow_inf_nan=False,
    )

    method: Literal["cash", "upi", "other"]

    settlement_transfer_id: uuid.UUID | None = None

    reference: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=255),
    ] | None = None

    notes: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=2000),
    ] | None = None


class PaymentResponse(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    settlement_transfer_id: uuid.UUID | None
    payer_member_id: uuid.UUID
    receiver_member_id: uuid.UUID
    recorded_by_user_id: uuid.UUID
    amount: Decimal
    method: str
    status: str
    reference: str | None
    notes: str | None
    created_at: datetime
    confirmed_at: datetime | None

    model_config = ConfigDict(from_attributes=True)