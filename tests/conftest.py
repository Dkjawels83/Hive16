"""Isolated tests. Never point these tests at a user's PostgreSQL database."""
import os
import tempfile

_test_dir = tempfile.TemporaryDirectory(prefix="roomsplit-tests-")
# Optional dedicated local PostgreSQL integration database. It is intentionally
# constrained because these tests drop and recreate tables.
_postgres_url = os.getenv("ROOMSPLIT_TEST_DATABASE_URL")
if _postgres_url:
    from sqlalchemy.engine import make_url
    parsed = make_url(_postgres_url)
    if parsed.host not in ("127.0.0.1", "localhost") or parsed.database != "roomsplit_integration_test":
        raise RuntimeError("Refusing to run destructive tests outside the dedicated local test database")
    os.environ["DATABASE_URL"] = _postgres_url
else:
    os.environ["DATABASE_URL"] = f"sqlite:///{_test_dir.name}/test.db"
os.environ["SECRET_KEY"] = "test-only-secret-key-at-least-thirty-two-characters"
os.environ["APP_ENV"] = "test"
os.environ["CORS_ORIGINS"] = '["http://localhost:5173"]'

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event

import app.models  # noqa: F401
from app.db.base import Base
from app.db.session import engine
from app.main import app


@event.listens_for(engine, "connect")
def _enable_fk(connection, record):
    if engine.dialect.name != "sqlite":
        return
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


@pytest.fixture
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def login(client, email="owner@example.com", name="Owner"):
    response = client.post("/api/v1/auth/register", json={
        "name": name, "email": email, "password": "test-password-123"
    })
    assert response.status_code == 201, response.text
    response = client.post("/api/v1/auth/login", json={
        "email": email, "password": "test-password-123"
    })
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}
