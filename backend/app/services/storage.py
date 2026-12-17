"""Filesystem storage under STORAGE_DIR/{firm}/{workspace}/{uuid}."""

from __future__ import annotations

import uuid
from pathlib import Path

from app.core.config import get_settings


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
    path = absolute_path(key)
    path.write_bytes(data)
    return key


def read_bytes(storage_key: str) -> bytes:
    path = absolute_path(storage_key)
    if not path.is_file():
        raise FileNotFoundError(storage_key)
    return path.read_bytes()


def delete_file(storage_key: str) -> None:
    path = absolute_path(storage_key)
    if path.is_file():
        path.unlink()
