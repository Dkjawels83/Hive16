import uuid
from decimal import Decimal, ROUND_DOWN


CENT = Decimal("0.01")
HUNDRED = Decimal("100")


def calculate_custom_split(
    total_amount: Decimal,
    amounts: dict[uuid.UUID, Decimal],
) -> dict[uuid.UUID, Decimal]:
    """Validate custom amounts and return the member shares."""
    if not amounts:
        raise ValueError("At least one member is required")

    for amount in amounts.values():
        if not amount.is_finite() or amount < 0:
            raise ValueError("Custom amounts must be finite and nonnegative")

        if amount.as_tuple().exponent < -2:
            raise ValueError(
                "Custom amounts cannot have more than two decimal places"
            )

    if sum(amounts.values(), Decimal("0.00")) != total_amount:
        raise ValueError("Custom amounts must add up to the item total")

    return {
        member_id: amount.quantize(CENT)
        for member_id, amount in amounts.items()
    }


def calculate_percentage_split(
    total_amount: Decimal,
    percentages: dict[uuid.UUID, Decimal],
) -> dict[uuid.UUID, Decimal]:
    """
    Split an item by percentages.

    Remaining paise are assigned to the largest fractional shares.
    Member ID is used to break ties consistently.
    """
    if not percentages:
        raise ValueError("At least one member is required")

    for percentage in percentages.values():
        if (
            not percentage.is_finite()
            or percentage < 0
            or percentage > HUNDRED
        ):
            raise ValueError("Each percentage must be between 0 and 100")

    if sum(percentages.values(), Decimal("0")) != HUNDRED:
        raise ValueError("Percentages must add up to 100")

    total_paise = int(total_amount * 100)

    base_shares: dict[uuid.UUID, int] = {}
    fractions: dict[uuid.UUID, Decimal] = {}

    for member_id, percentage in percentages.items():
        exact_paise = Decimal(total_paise) * percentage / HUNDRED
        base_paise = int(
            exact_paise.to_integral_value(rounding=ROUND_DOWN)
        )

        base_shares[member_id] = base_paise
        fractions[member_id] = exact_paise - Decimal(base_paise)

    remaining_paise = total_paise - sum(base_shares.values())

    ranked_members = sorted(
        percentages,
        key=lambda member_id: (-fractions[member_id], member_id.int),
    )

    for member_id in ranked_members[:remaining_paise]:
        base_shares[member_id] += 1

    return {
        member_id: (Decimal(paise) / HUNDRED).quantize(CENT)
        for member_id, paise in base_shares.items()
    }