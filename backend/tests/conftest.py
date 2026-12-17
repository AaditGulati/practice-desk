"""Pytest fixtures. Integration tests require TEST_DATABASE_URL (PostgreSQL)."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

import pytest

os.environ.setdefault("ENV", "test")
os.environ.setdefault("SESSION_SECRET", "test-secret-not-for-prod")

TEST_DB = os.environ.get("TEST_DATABASE_URL")


def pytest_configure(config):
    config.addinivalue_line("markers", "db: tests that require PostgreSQL (TEST_DATABASE_URL)")


@pytest.fixture(scope="session")
def db_engine():
    if not TEST_DB:
        pytest.skip("TEST_DATABASE_URL not set")
    os.environ["DATABASE_URL"] = TEST_DB
    from app.core.config import get_settings
    from app.core.database import Base
    import app.models  # noqa: F401
    from sqlalchemy import create_engine, text

    get_settings.cache_clear()
    engine = create_engine(TEST_DB, pool_pre_ping=True)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE INDEX IF NOT EXISTS ix_searchable_chunks_search_vector
                ON searchable_chunks USING GIN (search_vector)
                """
            )
        )
    yield engine
    Base.metadata.drop_all(bind=engine)
    get_settings.cache_clear()


@pytest.fixture()
def db(db_engine):
    from sqlalchemy.orm import sessionmaker

    Session = sessionmaker(bind=db_engine, autocommit=False, autoflush=False)
    session = Session()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture()
def client(db, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.core.config import get_settings
    from app.core.database import get_db
    from app.main import app

    storage = tmp_path / "storage"
    storage.mkdir()
    monkeypatch.setenv("STORAGE_DIR", str(storage))
    monkeypatch.setenv("DATABASE_URL", TEST_DB)
    get_settings.cache_clear()

    def _override():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = _override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    get_settings.cache_clear()


@pytest.fixture()
def register_user(client):
    def _reg(email: str | None = None, password: str = "password123", name: str = "Test User"):
        email = email or f"user-{uuid.uuid4().hex[:8]}@example.com"
        r = client.post(
            "/api/auth/register",
            json={"email": email, "password": password, "full_name": name},
        )
        assert r.status_code == 200, r.text
        return r.json()

    return _reg
