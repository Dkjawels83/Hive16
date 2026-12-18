from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from tests.conftest import login


def test_pending_payment_confirmation_and_cycle_reset(client):
    owner = login(client)
    group = client.post("/api/v1/groups", headers=owner, json={"name": "Payment group"}).json()
    group_id = group["id"]
    other = login(client, email="receiver@example.com", name="Receiver")
    result = client.post(f"/api/v1/groups/{group_id}/members", headers=owner,
                         json={"email": "receiver@example.com"})
    assert result.status_code == 201, result.text
    receiver_id = result.json()["id"]
    members = client.get(f"/api/v1/groups/{group_id}/members", headers=owner).json()
    payer_id = next(m["id"] for m in members if m["role"] == "owner")
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    result = client.post(f"/api/v1/groups/{group_id}/expenses", headers=owner, json={
        "title": "Lunch", "expense_date": today, "paid_by_member_id": payer_id,
        "items": [{"name": "Lunch", "quantity": "1", "unit_price": "120.00",
                   "member_ids": [payer_id, receiver_id]}],
    })
    assert result.status_code == 201, result.text
    result = client.post(f"/api/v1/groups/{group_id}/payments", headers=owner, json={
        "receiver_member_id": receiver_id, "amount": "20.00", "method": "cash",
    })
    assert result.status_code == 201, result.text
    payment_id = result.json()["id"]
    assert result.json()["status"] == "pending"
    balances_url = f"/api/v1/groups/{group_id}/balances"
    balances = {x["member_id"]: Decimal(x["net_balance"]) for x in client.get(balances_url, headers=owner).json()}
    assert balances[payer_id] == Decimal("60.00")
    complete_url = f"/api/v1/groups/{group_id}/settlements/complete"
    assert client.post(complete_url, headers=owner).status_code == 409
    confirm_url = f"/api/v1/groups/{group_id}/payments/{payment_id}/confirm"
    assert client.post(confirm_url, headers=owner).status_code == 403
    result = client.post(confirm_url, headers=other)
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "confirmed"
    assert client.post(confirm_url, headers=other).status_code == 409
    balances = {x["member_id"]: Decimal(x["net_balance"]) for x in client.get(balances_url, headers=owner).json()}
    assert balances[payer_id] == Decimal("80.00")
    assert balances[receiver_id] == Decimal("-80.00")
    complete = client.post(complete_url, headers=owner)
    assert complete.status_code == 201, complete.text
    assert len(complete.json()["snapshot"]["confirmed_payments"]) == 1
    assert all(Decimal(x["net_balance"]) == 0 for x in client.get(balances_url, headers=owner).json())


def test_pending_payment_can_be_cancelled(client):
    owner = login(client)
    group_id = client.post("/api/v1/groups", headers=owner, json={"name": "Group"}).json()["id"]
    login(client, email="receiver@example.com", name="Receiver")
    member = client.post(f"/api/v1/groups/{group_id}/members", headers=owner,
                         json={"email": "receiver@example.com"}).json()
    payment = client.post(f"/api/v1/groups/{group_id}/payments", headers=owner, json={
        "receiver_member_id": member["id"], "amount": "3.00", "method": "upi"}).json()
    cancelled = client.post(f"/api/v1/groups/{group_id}/payments/{payment['id']}/cancel", headers=owner)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "rejected"
