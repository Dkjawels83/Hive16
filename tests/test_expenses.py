from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from tests.conftest import login


def test_custom_percentage_and_invalid_expense_is_atomic(client):
    owner = login(client)
    group_id = client.post("/api/v1/groups", headers=owner, json={"name": "Flat"}).json()["id"]
    base = f"/api/v1/groups/{group_id}"
    payer = client.get(base + "/members", headers=owner).json()[0]["id"]
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    guest = client.post(base + "/guests", headers=owner, json={"name": "Guest", "joined_date": today}).json()["id"]
    payload = {"title": "Shopping", "expense_date": today, "paid_by_member_id": payer,
               "items": [{"name": "Milk", "quantity": "1", "unit_price": "100.00", "split_method": "custom",
                          "member_ids": [payer, guest], "allocations": [
                              {"member_id": payer, "value": "70"}, {"member_id": guest, "value": "30"}]},
                         {"name": "Breakfast", "quantity": "1", "unit_price": "99.99", "split_method": "percentage",
                          "member_ids": [payer, guest], "allocations": [
                              {"member_id": payer, "value": "50"}, {"member_id": guest, "value": "50"}]}]}
    payload["items"][1]["allocations"][1]["value"] = "40"
    invalid = client.post(base + "/expenses", headers=owner, json=payload)
    assert invalid.status_code == 400, invalid.text
    assert client.get(base + "/expenses", headers=owner).json() == []
    payload["items"][1]["allocations"][1]["value"] = "50"
    result = client.post(base + "/expenses", headers=owner, json=payload)
    assert result.status_code == 201, result.text
    expense = result.json()
    assert Decimal(expense["total_amount"]) == Decimal("199.99")
    for item in expense["items"]:
        assert sum(Decimal(s["amount"]) for s in item["splits"]) == Decimal(item["total_amount"])
    detail = client.get(base + "/expenses/" + expense["id"], headers=owner)
    assert detail.status_code == 200, detail.text
    assert len(detail.json()["items"]) == 2
    outsider = login(client, "outsider@example.com", "Outsider")
    assert client.get(base + "/expenses", headers=outsider).status_code == 404
    assert client.get(base + "/expenses/" + expense["id"], headers=outsider).status_code == 404


def test_update_open_expense_preserves_original_on_validation_failure_and_closed_is_immutable(client):
    owner = login(client)
    group_id = client.post("/api/v1/groups", headers=owner, json={"name": "Flat"}).json()["id"]
    base = f"/api/v1/groups/{group_id}"
    payer = client.get(base + "/members", headers=owner).json()[0]["id"]
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    guest = client.post(base + "/guests", headers=owner, json={"name": "Guest", "joined_date": today}).json()["id"]
    payload = {"title": "Rent", "expense_date": today, "paid_by_member_id": payer,
               "items": [{"name": "Rent", "quantity": "1", "unit_price": "100.00", "member_ids": [payer]}]}
    created = client.post(base + "/expenses", headers=owner, json=payload).json()
    url = base + "/expenses/" + created["id"]
    payload["items"][0]["member_ids"] = [payer, guest]
    updated = client.put(url, headers=owner, json=payload)
    assert updated.status_code == 200, updated.text
    assert len(updated.json()["items"][0]["splits"]) == 2
    assert len(client.get(base + "/expenses", headers=owner).json()) == 1
    payload["items"][0]["unit_price"] = "0"
    assert client.put(url, headers=owner, json=payload).status_code == 422
    assert len(client.get(url, headers=owner).json()["items"][0]["splits"]) == 2
    payload["items"][0]["unit_price"] = "100.00"
    assert client.post(base + "/settlements/complete", headers=owner).status_code == 201
    assert client.put(url, headers=owner, json=payload).status_code == 409


def test_roommate_added_at_hisaab_time_can_be_added_to_person_day_expense(client):
    owner = login(client)
    group_id = client.post("/api/v1/groups", headers=owner, json={"name": "Flat"}).json()["id"]
    base = f"/api/v1/groups/{group_id}"
    payer = client.get(base + "/members", headers=owner).json()[0]["id"]
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    start = today - timedelta(days=29)
    dates = client.put(base + f"/members/{payer}/dates", headers=owner,
                       json={"joined_date": start.isoformat()})
    assert dates.status_code == 200, dates.text
    payload = {"title": "Rent", "expense_date": today.isoformat(), "paid_by_member_id": payer,
        "items": [{"name": "Rent", "quantity": "1", "unit_price": "6000.00",
                   "split_method": "person_day", "period_start": start.isoformat(),
                   "period_end": today.isoformat(), "member_ids": [payer]}]}
    response = client.post(base + "/expenses", headers=owner, json=payload)
    assert response.status_code == 201, response.text
    expense_id = response.json()["id"]
    guest = client.post(base + "/guests", headers=owner, json={"name": "Five day guest",
        "joined_date": (today - timedelta(days=4)).isoformat(), "left_date": today.isoformat()})
    assert guest.status_code == 201, guest.text
    guest_id = guest.json()["id"]
    payload["items"][0]["member_ids"].append(guest_id)
    result = client.put(base + "/expenses/" + expense_id, headers=owner, json=payload)
    assert result.status_code == 200, result.text
    splits = {s["member_id"]: Decimal(s["amount"]) for s in result.json()["items"][0]["splits"]}
    assert splits[guest_id] == Decimal("857.14")
    assert client.put(base + f"/members/{guest_id}/dates", headers=owner,
                      json={"joined_date": start.isoformat()}).status_code == 409
    result = client.post(base + "/settlements/complete", headers=owner)
    assert result.status_code == 201, result.text
    assert result.json()["snapshot"]["transfers"][0]["payer_member_id"] == guest_id
