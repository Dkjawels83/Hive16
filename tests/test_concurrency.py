"""These races require PostgreSQL's real row locks."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from decimal import Decimal
from threading import Barrier
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app.db.session import SessionLocal, engine
from app.main import app
from app.models.settlement import Settlement
from app.models.settlement_transfer import SettlementTransfer
from tests.conftest import login


pytestmark = pytest.mark.skipif(engine.dialect.name != "postgresql", reason="requires PostgreSQL row locks")


def run_race(urls, headers):
    barrier = Barrier(len(urls))
    def worker(url):
        with TestClient(app) as client:
            barrier.wait(timeout=10)
            result = client.post(url, headers=headers)
            return result.status_code
    with ThreadPoolExecutor(max_workers=len(urls)) as pool:
        return list(pool.map(worker, urls))


def test_only_one_concurrent_hisaab_completion(client):
    owner = login(client)
    group_id = client.post("/api/v1/groups", headers=owner, json={"name": "Flat"}).json()["id"]
    base = f"/api/v1/groups/{group_id}"
    payer_id = client.get(base + "/members", headers=owner).json()[0]["id"]
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    response = client.post(base + "/expenses", headers=owner, json={"title": "Food", "expense_date": today,
        "paid_by_member_id": payer_id, "items": [{"name": "Food", "quantity": "1", "unit_price": "10.00", "member_ids": [payer_id]}]})
    assert response.status_code == 201, response.text
    url = base + "/settlements/complete"
    assert sorted(run_race([url, url], owner)) == [201, 409]
    assert len(client.get(base + "/settlements", headers=owner).json()) == 1


def test_concurrent_payment_confirmations_cannot_overpay(client):
    owner = login(client)
    group_id = client.post("/api/v1/groups", headers=owner, json={"name": "Flat"}).json()["id"]
    base = f"/api/v1/groups/{group_id}"
    receiver_headers = login(client, "receiver@example.com", "Receiver")
    receiver_id = client.post(base + "/members", headers=owner, json={"email": "receiver@example.com"}).json()["id"]
    payer_id = next(m["id"] for m in client.get(base + "/members", headers=owner).json() if m["role"] == "owner")
    import uuid
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    owner_id = client.get("/api/v1/users/me", headers=owner).json()["id"]
    with SessionLocal() as db:
        draft = Settlement(group_id=uuid.UUID(group_id), created_by_user_id=uuid.UUID(owner_id), period_start=today, period_end=today, status="draft")
        db.add(draft); db.flush()
        transfer = SettlementTransfer(settlement_id=draft.id, payer_member_id=uuid.UUID(payer_id), receiver_member_id=uuid.UUID(receiver_id), amount=Decimal("100"))
        db.add(transfer); db.flush(); transfer_id = str(transfer.id); db.commit()
    payment_ids = []
    for _ in range(2):
        response = client.post(base + "/payments", headers=owner, json={"receiver_member_id": receiver_id, "amount": "70", "method": "cash", "settlement_transfer_id": transfer_id})
        assert response.status_code == 201, response.text
        payment_ids.append(response.json()["id"])
    urls = [base + f"/payments/{payment_id}/confirm" for payment_id in payment_ids]
    assert sorted(run_race(urls, receiver_headers)) == [200, 409]
