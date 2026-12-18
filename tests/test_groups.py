from tests.conftest import login


def test_owner_is_required_to_add_admin_and_guest_cannot_be_admin(client):
    owner = login(client)
    group_id = client.post("/api/v1/groups", headers=owner, json={"name": "Flat"}).json()["id"]
    base = f"/api/v1/groups/{group_id}"
    admin = login(client, "admin@example.com", "Admin")
    assert client.post(base + "/members", headers=owner,
                       json={"email": "admin@example.com", "role": "admin"}).status_code == 201
    login(client, "other@example.com", "Other")
    assert client.post(base + "/members", headers=admin,
                       json={"email": "other@example.com", "role": "admin"}).status_code == 403
    from datetime import datetime
    from zoneinfo import ZoneInfo
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    guest = client.post(base + "/guests", headers=owner, json={"name": "No Login", "joined_date": today}).json()
    result = client.patch(base + "/members/" + guest["id"] + "/role", headers=owner, json={"role": "admin"})
    assert result.status_code == 400
