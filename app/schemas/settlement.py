import uuid
from decimal import Decimal
from datetime import date, datetime
from pydantic import BaseModel,model_validator, Field, StringConstraints
from typing import Any

class MemberBalanceResponse(BaseModel):
    member_id: uuid.UUID
    user_id: uuid.UUID | None
    name: str
    role: str
    expenses_paid: Decimal
    expense_share: Decimal
    payments_sent: Decimal
    payments_received: Decimal
    net_balance: Decimal

class TransferProposalResponse(BaseModel):
    payer_member_id: uuid.UUID
    receiver_member_id: uuid.UUID
    amount: Decimal


class SettlementPreviewResponse(BaseModel):
    group_id: uuid.UUID
    balances: list[MemberBalanceResponse]
    transfers: list[TransferProposalResponse]



class SettlementCreate(BaseModel):
    """Date range for a new settlement."""

    period_start: date
    period_end: date

    @model_validator(mode="after")
    def validate_period(self):
        if self.period_end < self.period_start:
            raise ValueError("Period end cannot be before period start")

        return self


class SettlementBalanceResponse(BaseModel):
    member_id: uuid.UUID
    amount_paid: Decimal
    expense_share: Decimal
    net_balance: Decimal


class SettlementTransferResponse(BaseModel):
    id: uuid.UUID
    payer_member_id: uuid.UUID
    receiver_member_id: uuid.UUID
    amount: Decimal


class SettlementDetailResponse(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    created_by_user_id: uuid.UUID
    period_start: date
    period_end: date
    status: str
    created_at: datetime
    closed_at: datetime | None

    balances: list[SettlementBalanceResponse]
    transfers: list[SettlementTransferResponse]


class HisaabSummaryResponse(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    created_by_user_id: uuid.UUID
    period_start: date
    period_end: date
    status: str
    created_at: datetime
    closed_at: datetime | None
    model_config = {"from_attributes": True}


class HisaabResponse(HisaabSummaryResponse):
    """A completed cycle; snapshot values are as they were at completion."""

    snapshot: dict[str, Any] | None
