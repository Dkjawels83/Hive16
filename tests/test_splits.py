import uuid
from datetime import date
from decimal import Decimal

import pytest

from app.calculators.custom_split import calculate_custom_split, calculate_percentage_split
from app.calculators.debt_simplifier import simplify_debts
from app.calculators.equal_split import calculate_equal_split
from app.calculators.person_day import MembershipPeriod, calculate_person_day_split


def test_split_methods_and_validation():
    a, b, c = [uuid.UUID(int=i) for i in (1, 2, 3)]
    assert sorted(calculate_equal_split(Decimal("100.00"), [c, a, b]).values()) == [Decimal("33.33"), Decimal("33.33"), Decimal("33.34")]
    assert calculate_custom_split(Decimal("100.00"), {a: Decimal("70"), b: Decimal("30")})[a] == Decimal("70.00")
    with pytest.raises(ValueError):
        calculate_custom_split(Decimal("100.00"), {a: Decimal("70")})
    result = calculate_percentage_split(Decimal("0.01"), {a: Decimal("50"), b: Decimal("50")})
    assert sum(result.values()) == Decimal("0.01")
    assert result[a] == Decimal("0.01")
    with pytest.raises(ValueError):
        calculate_percentage_split(Decimal("100"), {a: Decimal("90")})


def test_person_day_and_debt_simplifier():
    a, b = uuid.uuid4(), uuid.uuid4()
    period = [MembershipPeriod(a, date(2026, 11, 1)), MembershipPeriod(b, date(2026, 11, 26))]
    shares = calculate_person_day_split(Decimal("6000.00"), date(2026, 11, 1), date(2026, 11, 30), period)
    assert shares[a] == Decimal("5142.86")
    assert shares[b] == Decimal("857.14")
    proposals = simplify_debts({a: shares[b], b: -shares[b]})
    assert len(proposals) == 1
    assert (proposals[0].payer_member_id, proposals[0].receiver_member_id, proposals[0].amount) == (b, a, Decimal("857.14"))
    with pytest.raises(ValueError):
        simplify_debts({a: Decimal("0.01")})
