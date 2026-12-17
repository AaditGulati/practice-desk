"""Workspace-scoped SHA-256 deduplication."""

from __future__ import annotations

import io

from fastapi.testclient import TestClient


def _setup_workspace(client: TestClient, register_user):
    register_user()
    firm = client.post("/api/firms", json={"name": "Dedup Firm"}).json()
    ws = client.post(f"/api/firms/{firm['id']}/clients", json={"name": "WS"}).json()
    return firm, ws


def _tiny_png() -> bytes:
    # 1x1 PNG
    return (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
        b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
    )


def test_dedup_returns_existing(client, register_user):
    firm, ws = _setup_workspace(client, register_user)
    data = _tiny_png()
    files = {"files": ("a.png", io.BytesIO(data), "image/png")}
    r1 = client.post(
        f"/api/firms/{firm['id']}/clients/{ws['id']}/documents",
        files=files,
    )
    assert r1.status_code == 200, r1.text
    docs1 = r1.json()["documents"]
    assert len(docs1) == 1
    assert docs1[0]["deduplicated"] is False

    files = {"files": ("a-copy.png", io.BytesIO(data), "image/png")}
    r2 = client.post(
        f"/api/firms/{firm['id']}/clients/{ws['id']}/documents",
        files=files,
    )
    assert r2.status_code == 200, r2.text
    docs2 = r2.json()["documents"]
    assert docs2[0]["id"] == docs1[0]["id"]
    assert docs2[0]["deduplicated"] is True


def test_delete_removes_document_and_invalidates_workspace_cache(client, register_user, db):
    from app.retrieval.indexer import get_revision

    firm, ws = _setup_workspace(client, register_user)
    up = client.post(
        f"/api/firms/{firm['id']}/clients/{ws['id']}/documents",
        files={"files": ("d.png", io.BytesIO(_tiny_png()), "image/png")},
    ).json()["documents"][0]
    before = get_revision(db, ws["id"])
    r = client.delete(f"/api/documents/{up['id']}")
    assert r.status_code == 204, r.text
    assert client.get(f"/api/documents/{up['id']}").status_code == 404
    assert get_revision(db, ws["id"]) == before + 1


def test_delete_removes_document_and_invalidates_workspace_cache(client, register_user, db):
    from app.retrieval.indexer import get_revision

    firm, ws = _setup_workspace(client, register_user)
    up = client.post(
        f"/api/firms/{firm['id']}/clients/{ws['id']}/documents",
        files={"files": ("d.png", io.BytesIO(_tiny_png()), "image/png")},
    ).json()["documents"][0]
    before = get_revision(db, ws["id"])
    r = client.delete(f"/api/documents/{up['id']}")
    assert r.status_code == 204, r.text
    assert client.get(f"/api/documents/{up['id']}").status_code == 404
    assert get_revision(db, ws["id"]) == before + 1


def test_concurrent_identical_uploads_create_one_document(db_engine, tmp_path, monkeypatch):
    import threading
    from uuid import uuid4

    from fastapi import UploadFile
    from sqlalchemy import func, select
    from sqlalchemy.orm import sessionmaker

    from app.core.config import get_settings
    from app.models.document import Document
    from app.models.firm import ClientWorkspace, Firm
    from app.services import documents as doc_service
    from app.services import storage as storage_service

    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    get_settings.cache_clear()
    Session = sessionmaker(bind=db_engine)
    with Session() as s:
        firm = Firm(id=str(uuid4()), name=f"Race {uuid4().hex[:6]}")
        s.add(firm)
        s.flush()
        ws = ClientWorkspace(id=str(uuid4()), firm_id=firm.id, name="Race WS")
        s.add(ws)
        s.commit()
        firm_id, ws_id = firm.id, ws.id

    both_checked = threading.Barrier(2, timeout=10)
    real_save = storage_service.save_bytes

    def save_after_both_checked(*args, **kwargs):
        both_checked.wait()
        return real_save(*args, **kwargs)

    monkeypatch.setattr(storage_service, "save_bytes", save_after_both_checked)
    data = _tiny_png()
    results, errors = [], []

    def upload(name):
        with Session() as s:
            try:
                doc, _job, deduped = doc_service.upload_document(
                    s, firm_id=firm_id, workspace_id=ws_id, file=UploadFile(io.BytesIO(data), filename=name)
                )
                results.append((doc.id, deduped))
            except Exception as exc:  # noqa: BLE001
                errors.append(exc)

    threads = [threading.Thread(target=upload, args=(n,)) for n in ("a.png", "b.png")]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert len({doc_id for doc_id, _ in results}) == 1
    assert sorted(d for _, d in results) == [False, True]
    with Session() as s:
        count = s.scalar(select(func.count()).select_from(Document).where(Document.client_workspace_id == ws_id))
    assert count == 1
    assert len(list(tmp_path.rglob("*.png"))) == 1
    get_settings.cache_clear()
