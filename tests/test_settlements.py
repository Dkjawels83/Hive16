from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from tests.conftest import login


def test_guest_person_days_complete_hisaab_and_restart_on_same_day(client):
    headers = login(client)
    response = client.post("/api/v1/groups", headers=headers, json={"name": "Flat"})
    assert response.status_code == 201, response.text
    group_id = response.json()["id"]
    members_url = f"/api/v1/groups/{group_id}/members"
    owner_id = client.get(members_url, headers=headers).json()[0]["id"]
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    start = today - timedelta(days=29)
    # Set the owner's actual historical joining date before adding expenses.
    dates = client.put(f"/api/v1/groups/{group_id}/members/{owner_id}/dates", headers=headers,
                       json={"joined_date": start.isoformat()})
    assert dates.status_code == 200, dates.text
    response = client.post(f"/api/v1/groups/{group_id}/guests", headers=headers, json={
        "name": "Guest", "joined_date": (today - timedelta(days=4)).isoformat(),
        "left_date": today.isoformat(),
    })
    assert response.status_code == 201, response.text
    guest_id = response.json()["id"]
    assert response.json()["user_id"] is None
    assert any(x["id"] == guest_id for x in client.get(members_url, headers=headers).json())
    expense_url = f"/api/v1/groups/{group_id}/expenses"
    payload = {
        "title": "Rent", "expense_date": today.isoformat(), "paid_by_member_id": owner_id,
        "items": [{"name": "Rent", "quantity": "1", "unit_price": "6000.00",
                   "split_method": "person_day", "period_start": start.isoformat(),
                   "period_end": today.isoformat(), "member_ids": [owner_id, guest_id]}],
    }
    response = client.post(expense_url, headers=headers, json=payload)
    assert response.status_code == 201, response.text
    expense_id = response.json()["id"]
    split = {s["member_id"]: Decimal(s["amount"]) for s in response.json()["items"][0]["splits"]}
    assert split == {owner_id: Decimal("5142.86"), guest_id: Decimal("857.14")}
    balance_url = f"/api/v1/groups/{group_id}/balances"
    result = client.get(balance_url, headers=headers)
    assert result.status_code == 200, result.text
    balances = {x["member_id"]: Decimal(x["net_balance"]) for x in result.json()}
    assert balances == {owner_id: Decimal("857.14"), guest_id: Decimal("-857.14")}
    preview = client.get(f"/api/v1/groups/{group_id}/settlement-preview", headers=headers)
    assert preview.status_code == 200, preview.text
    assert preview.json()["transfers"][0]["payer_member_id"] == guest_id
    complete_url = f"/api/v1/groups/{group_id}/settlements/complete"
    complete = client.post(complete_url, headers=headers)
    assert complete.status_code == 201, complete.text
    completed_id = complete.json()["id"]
    saved_snapshot = complete.json()["snapshot"]
    assert len(saved_snapshot["expenses"]) == 1
    assert saved_snapshot["expenses"][0]["id"] == expense_id
    assert saved_snapshot["expenses"][0]["is_completed"] is True
    assert all(Decimal(x["net_balance"]) == 0 for x in client.get(balance_url, headers=headers).json())
    assert client.post(complete_url, headers=headers).status_code == 409
    assert len(client.get(expense_url, params={"completed": "true"}, headers=headers).json()) == 1
    assert len(client.get(expense_url, params={"completed": "false"}, headers=headers).json()) == 0
    # Same day must be allowed after a previous cycle was completed.
    payload["title"] = "New cycle"
    result = client.post(expense_url, headers=headers, json=payload)
    assert result.status_code == 201, result.text
    history = client.get(f"/api/v1/groups/{group_id}/settlements/{completed_id}", headers=headers)
    assert history.status_code == 200, history.text
    assert history.json()["snapshot"] == saved_snapshot
    assert len(client.get(expense_url, params={"completed": "false"}, headers=headers).json()) == 1
    dashboard = client.get(f"/api/v1/groups/{group_id}/dashboard", headers=headers)
    assert dashboard.status_code == 200, dashboard.text
    assert Decimal(dashboard.json()["total_expenses"]) == Decimal("12000.00")
    assert Decimal(dashboard.json()["current_cycle_expenses"]) == Decimal("6000.00")
    analytics = client.get(f"/api/v1/groups/{group_id}/analytics", headers=headers)
    assert analytics.status_code == 200, analytics.text
    assert analytics.json()["expense_count"] == 2
    assert Decimal(analytics.json()["categories"][0]["amount"]) == Decimal("12000.00")
    assert client.get(f"/api/v1/groups/{group_id}/analytics", params={"from_date": "2027-02-02", "to_date": "2026-01-01"}, headers=headers).status_code == 422
    second = client.post(complete_url, headers=headers)
    assert second.status_code == 201, second.text
    assert len(client.get(f"/api/v1/groups/{group_id}/settlements", headers=headers).json()) == 2


def test_group_privacy_and_completion_permission(client):
    owner = login(client)
    group = client.post("/api/v1/groups", headers=owner, json={"name": "Private"}).json()
    group_id = group["id"]
    assert client.get(f"/api/v1/groups/{group_id}", headers=owner).status_code == 200
    outsider = login(client, email="other@example.com", name="Other")
    assert client.get(f"/api/v1/groups/{group_id}", headers=outsider).status_code == 404
    assert client.get(f"/api/v1/groups/{group_id}/balances", headers=outsider).status_code == 404
    assert client.post(f"/api/v1/groups/{group_id}/settlements/complete", headers=outsider).status_code == 404
    result = client.post(f"/api/v1/groups/{group_id}/members", headers=owner, json={"email": "other@example.com"})
    assert result.status_code == 201, result.text
    assert client.post(f"/api/v1/groups/{group_id}/settlements/complete", headers=outsider).status_code == 403
