import uuid
from dataclasses import dataclass
from decimal import Decimal


CENT = Decimal("0.01")


@dataclass(frozen=True)
class TransferProposal:
    payer_member_id: uuid.UUID
    receiver_member_id: uuid.UUID
    amount: Decimal


def simplify_debts(
    balances: dict[uuid.UUID, Decimal],
) -> list[TransferProposal]:
    """
    Create transfers that settle a set of member balances.

    Positive balance: member should receive money.
    Negative balance: member needs to pay money.
    """
    balances_in_paise: dict[uuid.UUID, int] = {}

    for member_id, balance in balances.items():
        if not isinstance(balance, Decimal) or not balance.is_finite():
            raise ValueError("Balances must be finite Decimal values")

        paise = balance * 100

        if paise != paise.to_integral_value():
            raise ValueError("Balances cannot contain fractions of a paise")

        balances_in_paise[member_id] = int(paise)

    if sum(balances_in_paise.values()) != 0:
        raise ValueError("Balances must add up to zero")

    creditors = sorted(
        [
            [member_id, amount]
            for member_id, amount in balances_in_paise.items()
            if amount > 0
        ],
        key=lambda item: (-item[1], item[0].int),
    )

    debtors = sorted(
        [
            [member_id, -amount]
            for member_id, amount in balances_in_paise.items()
            if amount < 0
        ],
        key=lambda item: (-item[1], item[0].int),
    )

    proposals: list[TransferProposal] = []
    creditor_index = 0
    debtor_index = 0

    while creditor_index < len(creditors) and debtor_index < len(debtors):
        creditor_id, amount_to_receive = creditors[creditor_index]
        debtor_id, amount_to_pay = debtors[debtor_index]

        transfer_paise = min(amount_to_receive, amount_to_pay)

        proposals.append(
            TransferProposal(
                payer_member_id=debtor_id,
                receiver_member_id=creditor_id,
                amount=(Decimal(transfer_paise) / 100).quantize(CENT),
            )
        )

        creditors[creditor_index][1] -= transfer_paise
        debtors[debtor_index][1] -= transfer_paise

        if creditors[creditor_index][1] == 0:
            creditor_index += 1

        if debtors[debtor_index][1] == 0:
            debtor_index += 1

    return proposals