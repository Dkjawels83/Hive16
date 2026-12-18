import uuid
from decimal import Decimal


CENT = Decimal("0.01")


def calculate_equal_split(
    total_amount: Decimal,
    member_ids: list[uuid.UUID],
) -> dict[uuid.UUID, Decimal]:
    """
    Split an amount equally between members.

    Any remaining paise are assigned deterministically by member ID.
    """
    if not isinstance(total_amount, Decimal):
        raise ValueError("Total amount must be a Decimal")

    if not total_amount.is_finite() or total_amount <= 0:
        raise ValueError("Total amount must be a positive, finite number")

    if total_amount.as_tuple().exponent < -2:
        raise ValueError("Total amount cannot have more than two decimal places")

    if not member_ids:
        raise ValueError("At least one member is required")

    if len(member_ids) != len(set(member_ids)):
        raise ValueError("Duplicate members are not allowed")

    sorted_member_ids = sorted(member_ids)

    total_paise = int(total_amount * 100)
    base_paise, remainder = divmod(total_paise, len(sorted_member_ids))

    shares: dict[uuid.UUID, Decimal] = {}

    for index, member_id in enumerate(sorted_member_ids):
        member_paise = base_paise + (1 if index < remainder else 0)
        shares[member_id] = (Decimal(member_paise) / 100).quantize(CENT)

    return shares