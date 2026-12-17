"""Storage backends and hosted-database URL handling."""

from __future__ import annotations

import pytest

from app.core.config import normalize_database_url


def test_hosted_postgres_urls_use_psycopg_driver():
    assert normalize_database_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert normalize_database_url("postgresql://u:p@h/db?sslmode=require") == "postgresql+psycopg://u:p@h/db?sslmode=require"
    assert normalize_database_url("postgresql+psycopg://u:p@h/db") == "postgresql+psycopg://u:p@h/db"


def test_database_storage_backend_round_trip(db_engine, monkeypatch):
    from sqlalchemy.orm import sessionmaker

    from app.core import database
    from app.core.config import get_settings
    from app.services import storage

    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=db_engine))
    monkeypatch.setenv("STORAGE_BACKEND", "database")
    get_settings.cache_clear()
    try:
        data = b"%PDF-1.4 stored in postgres"
        key = storage.save_bytes("firm", "workspace", data, "scan.pdf")
        assert key.endswith(".pdf")
        assert storage.read_bytes(key) == data

        with storage.local_copy(key) as path:
            assert path.suffix == ".pdf"
            assert path.read_bytes() == data
            tmp = path
        assert not tmp.exists()

        storage.delete_file(key)
        with pytest.raises(FileNotFoundError):
            storage.read_bytes(key)
    finally:
        get_settings.cache_clear()
