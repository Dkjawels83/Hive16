import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel

from app.schemas.settlement import MemberBalanceResponse, TransferProposalResponse


class DashboardResponse(BaseModel):
    group_id: uuid.UUID
    total_expenses: Decimal
    current_cycle_expenses: Decimal
    current_cycle_outstanding: Decimal
    completed_hisaab_count: int
    balances: list[MemberBalanceResponse]
    suggested_transfers: list[TransferProposalResponse]


class CategorySpending(BaseModel):
    category: str
    amount: Decimal


class MonthlySpending(BaseModel):
    year: int
    month: int
    amount: Decimal


class AnalyticsResponse(BaseModel):
    group_id: uuid.UUID
    from_date: date | None
    to_date: date | None
    total_amount: Decimal
    expense_count: int
    categories: list[CategorySpending]
    monthly: list[MonthlySpending]
