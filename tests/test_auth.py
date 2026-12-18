from tests.conftest import login


def test_authentication_session_and_logout(client):
    headers = login(client)
    assert client.get("/api/v1/users/me", headers=headers).status_code == 200
    assert client.post("/api/v1/auth/refresh").status_code == 403
    assert client.post("/api/v1/auth/refresh", headers={"Referer": "https://untrusted.example/"}).status_code == 403
    assert client.post("/api/v1/auth/refresh", headers={"Origin": "https://untrusted.example", "Referer": "http://localhost:5173/"}).status_code == 403
    assert client.post("/api/v1/auth/refresh", headers={"Referer": "http://localhost:5173/"}).status_code == 200
    origin = {"Origin": "http://localhost:5173"}
    response = client.post("/api/v1/auth/refresh", headers=origin)
    assert response.status_code == 200, response.text
    new_headers = {"Authorization": "Bearer " + response.json()["access_token"]}
    assert client.post("/api/v1/auth/logout", headers=origin).status_code == 204
    assert client.get("/api/v1/users/me", headers=new_headers).status_code == 401
    assert client.post("/api/v1/auth/refresh", headers=origin).status_code == 401


def test_registration_duplicate_email_and_login(client):
    login(client, email="owner@example.com")
    result = client.post("/api/v1/auth/register", json={"name": "Another", "email": "OWNER@example.com", "password": "test-password-123"})
    assert result.status_code == 409
    assert client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "wrong"}).status_code == 401
    assert client.post("/api/v1/auth/login", headers={"Origin": "https://untrusted.example"},
                       json={"email": "owner@example.com", "password": "test-password-123"}).status_code == 403


def test_expired_session_cannot_refresh_or_use_access_token(client):
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import select
    from app.db.session import SessionLocal
    from app.models.user_session import UserSession

    headers = login(client)
    with SessionLocal() as db:
        session = db.scalar(select(UserSession))
        created_at = session.created_at
        expires_at = session.expires_at
        assert timedelta(days=29, hours=23) < (expires_at - created_at) < timedelta(days=30, minutes=1)
        session.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
    assert client.get("/api/v1/users/me", headers=headers).status_code == 401
    assert client.post("/api/v1/auth/refresh", headers={"Origin": "http://localhost:5173"}).status_code == 401
