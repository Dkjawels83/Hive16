import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal


CENT = Decimal("0.01")
MAX_AMOUNT = Decimal("9999999999.99")


@dataclass(frozen=True)
class MembershipPeriod:
    member_id: uuid.UUID
    joined_date: date
    left_date: date | None = None


def calculate_person_day_split(
    total_amount: Decimal,
    period_start: date,
    period_end: date,
    memberships: list[MembershipPeriod],
) -> dict[uuid.UUID, Decimal]:
    """
    Split an amount according to each member's days in the period.

    Joining and leaving dates are inclusive. Remaining paise are
    assigned by largest remainder, with member ID as a tie-breaker.
    """
    if not isinstance(total_amount, Decimal):
        raise ValueError("Total amount must be a Decimal")

    if not total_amount.is_finite() or not (
        Decimal("0") < total_amount <= MAX_AMOUNT
    ):
        raise ValueError("Total amount is outside the supported range")

    if total_amount.as_tuple().exponent < -2:
        raise ValueError("Total amount cannot have more than two decimal places")

    if period_end < period_start:
        raise ValueError("Period end cannot be before period start")

    if not memberships:
        raise ValueError("At least one membership is required")

    member_ids = [membership.member_id for membership in memberships]

    if len(member_ids) != len(set(member_ids)):
        raise ValueError("Duplicate membership IDs are not allowed")

    days_by_member: dict[uuid.UUID, int] = {}

    for membership in memberships:
        if (
            membership.left_date is not None
            and membership.left_date < membership.joined_date
        ):
            raise ValueError("Leaving date cannot be before joining date")

        start = max(period_start, membership.joined_date)
        end = min(
            period_end,
            membership.left_date or period_end,
        )

        if start > end:
            raise ValueError(
                f"Membership {membership.member_id} does not overlap the period"
            )

        days_by_member[membership.member_id] = (end - start).days + 1

    total_person_days = sum(days_by_member.values())
    total_paise = int(total_amount * 100)

    shares_in_paise: dict[uuid.UUID, int] = {}
    remainders: dict[uuid.UUID, int] = {}

    for member_id, days in days_by_member.items():
        share, remainder = divmod(total_paise * days, total_person_days)
        shares_in_paise[member_id] = share
        remainders[member_id] = remainder

    remaining_paise = total_paise - sum(shares_in_paise.values())

    ranked_members = sorted(
        days_by_member,
        key=lambda member_id: (-remainders[member_id], member_id.int),
    )

    for member_id in ranked_members[:remaining_paise]:
        shares_in_paise[member_id] += 1

    return {
        member_id: (Decimal(paise) / 100).quantize(CENT)
        for member_id, paise in shares_in_paise.items()
    }