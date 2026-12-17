#!/usr/bin/env python3
"""Import demo fixtures into seeded workspaces via the real upload API path.

Requires: API running OR direct service import with DB + storage.
Default: direct DB/storage path using document service (same validation/dedup as API).

Usage:
  set DATABASE_URL=...
  python scripts/seed_demo.py
  python scripts/import_fixtures.py --fixtures-dir fixtures
"""

from __future__ import annotations

import argparse
import mimetypes
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy.orm import Session

from fastapi import UploadFile
from starlette.datastructures import Headers

from app.core.database import SessionLocal
from app.models import ClientWorkspace, Firm, User
from app.services import documents as document_service


CLIENT_FOLDERS = {
    "Juniper Transit": "01_Juniper_Transit",
    "Meridian Venue Works": "02_Meridian_Venue_Works",
    "Cedar Fulfilment": "03_Cedar_Fulfilment",
    "OCR And Recovery Lab": "04_OCR_And_Recovery",
}


def make_upload(path: Path) -> UploadFile:
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    fh = path.open("rb")
    return UploadFile(
        file=fh,
        filename=path.name,
        headers=Headers({"content-type": content_type}),
    )


def find_client(db: Session, name: str) -> ClientWorkspace:
    client = db.query(ClientWorkspace).filter(ClientWorkspace.name == name).one_or_none()
    if not client:
        raise SystemExit(f"Client workspace not found: {name}. Run seed_demo.py first.")
    return client


def import_folder(db: Session, client: ClientWorkspace, folder: Path, actor: User) -> None:
    del actor  # uploads are authorized separately when using the HTTP API
    files = sorted(
        p
        for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() in {".pdf", ".png", ".jpg", ".jpeg"}
    )
    print(f"Importing {len(files)} files → {client.name}")
    for path in files:
        upload = make_upload(path)
        try:
            doc, _job, deduped = document_service.upload_document(
                db,
                firm_id=client.firm_id,
                workspace_id=client.id,
                file=upload,
            )
            print(f"  {'DEDUP' if deduped else 'NEW'} {path.name} → {doc.id} ({doc.status})")
        finally:
            upload.file.close()



def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--fixtures-dir",
        type=Path,
        default=ROOT / "fixtures",
        help="Path to extracted UBI_SDE_Dense_Demo_Fixtures contents",
    )
    args = parser.parse_args()
    fixtures = args.fixtures_dir
    if not fixtures.is_dir():
        raise SystemExit(f"Fixtures dir missing: {fixtures}")

    db = SessionLocal()
    try:
        owner = (
            db.query(User)
            .filter(User.email == "owner_a@demo.practicedesk.local")
            .one_or_none()
        )
        owner_b = (
            db.query(User)
            .filter(User.email == "owner_b@demo.practicedesk.local")
            .one_or_none()
        )
        if not owner or not owner_b:
            raise SystemExit("Seed users missing. Run scripts/seed_demo.py first.")

        for client_name, folder_name in CLIENT_FOLDERS.items():
            folder = fixtures / folder_name
            if not folder.is_dir():
                print(f"Skip missing folder {folder}")
                continue
            client = find_client(db, client_name)
            actor = owner_b if client_name == "Cedar Fulfilment" else owner
            # Ensure firm exists linkage
            _ = db.query(Firm).filter(Firm.id == client.firm_id).one()
            import_folder(db, client, folder, actor)

        print("Fixture import complete. Start the worker to process Queued jobs.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
