"""File storage keyed by {firm}/{workspace}/{uuid}.

Backends (STORAGE_BACKEND):
- local: files under STORAGE_DIR.
- database: bytes in the stored_files table, for hosts whose disk is wiped on restart.
"""

from __future__ import annotations

import os
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.core.config import get_settings


def _use_database() -> bool:
    return get_settings().STORAGE_BACKEND == "database"


def storage_root() -> Path:
    root = Path(get_settings().STORAGE_DIR)
    root.mkdir(parents=True, exist_ok=True)
    return root


def build_storage_key(firm_id: str, workspace_id: str, filename: str | None = None) -> str:
    ext = ""
    if filename and "." in filename:
        ext = "." + filename.rsplit(".", 1)[-1].lower()
    name = f"{uuid.uuid4().hex}{ext}"
    return f"{firm_id}/{workspace_id}/{name}"


def absolute_path(storage_key: str) -> Path:
    path = storage_root() / storage_key
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def save_bytes(firm_id: str, workspace_id: str, data: bytes, filename: str | None = None) -> str:
    key = build_storage_key(firm_id, workspace_id, filename)
    if _use_database():
        from app.core.database import SessionLocal
        from app.models import StoredFile

        with SessionLocal() as db:
            db.add(StoredFile(storage_key=key, data=data, size_bytes=len(data)))
            db.commit()
        return key
    absolute_path(key).write_bytes(data)
    return key


def read_bytes(storage_key: str) -> bytes:
    if _use_database():
        from app.core.database import SessionLocal
        from app.models import StoredFile

        with SessionLocal() as db:
            row = db.get(StoredFile, storage_key)
            if row is None:
                raise FileNotFoundError(storage_key)
            return bytes(row.data)
    path = absolute_path(storage_key)
    if not path.is_file():
        raise FileNotFoundError(storage_key)
    return path.read_bytes()


def delete_file(storage_key: str) -> None:
    if _use_database():
        from app.core.database import SessionLocal
        from app.models import StoredFile

        with SessionLocal() as db:
            db.query(StoredFile).filter(StoredFile.storage_key == storage_key).delete()
            db.commit()
        return
    path = absolute_path(storage_key)
    if path.is_file():
        path.unlink()


@contextmanager
def local_copy(storage_key: str) -> Iterator[Path]:
    """Yield a filesystem path for libraries that need one (PyMuPDF, pdfplumber, Tesseract)."""
    if not _use_database():
        path = absolute_path(storage_key)
        if not path.is_file():
            raise FileNotFoundError(storage_key)
        yield path
        return
    data = read_bytes(storage_key)
    fd, tmp = tempfile.mkstemp(suffix=Path(storage_key).suffix)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        yield Path(tmp)
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
