#!/usr/bin/env python3
"""Seed Firm A / Firm B demo memberships for Practice Desk.

Does not seed fabricated extraction results or chat answers.
Credentials come from DEMO_PASSWORD / env — never hardcode production secrets.
"""

from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.core.security import hash_password
from app.models import (
    ClientMembership,
    ClientWorkspace,
    Firm,
    FirmMembership,
    User,
    WorkspaceIndexRevision,
)


DEMO_PASSWORD = os.getenv("DEMO_PASSWORD") or secrets.token_urlsafe(12)

USERS = [
    # Firm A
    ("owner_a@demo.practicedesk.local", "Priya Shah", "Firm A Owner"),
    ("acct_juniper@demo.practicedesk.local", "Arjun Mehta", "Juniper Accountant"),
    ("acct_meridian@demo.practicedesk.local", "Neha Kapoor", "Meridian Accountant"),
    ("client_juniper@demo.practicedesk.local", "Juniper Client", "Juniper Client User"),
    # Firm B
    ("owner_b@demo.practicedesk.local", "Sam Okonkwo", "Firm B Owner"),
    ("acct_cedar@demo.practicedesk.local", "Elena Rossi", "Cedar Accountant"),
    ("client_cedar@demo.practicedesk.local", "Cedar Client", "Cedar Client User"),
]


def get_or_create_user(db: Session, email: str, full_name: str) -> User:
    user = db.query(User).filter(User.email == email.lower()).one_or_none()
    if user:
        return user
    user = User(
        email=email.lower(),
        full_name=full_name,
        password_hash=hash_password(DEMO_PASSWORD),
    )
    db.add(user)
    db.flush()
    return user


def get_or_create_firm(db: Session, name: str) -> Firm:
    firm = db.query(Firm).filter(Firm.name == name).one_or_none()
    if firm:
        return firm
    firm = Firm(name=name)
    db.add(firm)
    db.flush()
    return firm


def ensure_firm_member(db: Session, firm_id: str, user_id: str, role: str) -> None:
    existing = (
        db.query(FirmMembership)
        .filter_by(firm_id=firm_id, user_id=user_id)
        .one_or_none()
    )
    if existing:
        existing.role = role
        return
    db.add(FirmMembership(firm_id=firm_id, user_id=user_id, role=role))


def get_or_create_client(db: Session, firm_id: str, name: str) -> ClientWorkspace:
    client = (
        db.query(ClientWorkspace)
        .filter_by(firm_id=firm_id, name=name)
        .one_or_none()
    )
    if client:
        return client
    client = ClientWorkspace(firm_id=firm_id, name=name)
    db.add(client)
    db.flush()
    if not db.query(WorkspaceIndexRevision).filter_by(client_workspace_id=client.id).first():
        db.add(WorkspaceIndexRevision(client_workspace_id=client.id, revision=0))
    return client


def ensure_client_member(db: Session, client_id: str, user_id: str, role: str) -> None:
    existing = (
        db.query(ClientMembership)
        .filter_by(client_workspace_id=client_id, user_id=user_id)
        .one_or_none()
    )
    if existing:
        existing.role = role
        return
    db.add(
        ClientMembership(
            client_workspace_id=client_id,
            user_id=user_id,
            role=role,
        )
    )


def main() -> None:
    settings = get_settings()
    print(f"Seeding against {settings.DATABASE_URL.split('@')[-1]}")
    # Ensure model metadata is imported
    import app.models  # noqa: F401

    db = SessionLocal()
    try:
        users = {email: get_or_create_user(db, email, name) for email, name, _ in USERS}

        firm_a = get_or_create_firm(db, "Harbour Ledger Associates")
        firm_b = get_or_create_firm(db, "Northline Practice Group")

        ensure_firm_member(db, firm_a.id, users["owner_a@demo.practicedesk.local"].id, "owner")
        ensure_firm_member(db, firm_a.id, users["acct_juniper@demo.practicedesk.local"].id, "accountant")
        ensure_firm_member(db, firm_a.id, users["acct_meridian@demo.practicedesk.local"].id, "accountant")
        ensure_firm_member(db, firm_a.id, users["client_juniper@demo.practicedesk.local"].id, "client_user")

        ensure_firm_member(db, firm_b.id, users["owner_b@demo.practicedesk.local"].id, "owner")
        ensure_firm_member(db, firm_b.id, users["acct_cedar@demo.practicedesk.local"].id, "accountant")
        ensure_firm_member(db, firm_b.id, users["client_cedar@demo.practicedesk.local"].id, "client_user")

        juniper = get_or_create_client(db, firm_a.id, "Juniper Transit")
        meridian = get_or_create_client(db, firm_a.id, "Meridian Venue Works")
        cedar = get_or_create_client(db, firm_b.id, "Cedar Fulfilment")

        ensure_client_member(db, juniper.id, users["acct_juniper@demo.practicedesk.local"].id, "accountant")
        ensure_client_member(db, juniper.id, users["client_juniper@demo.practicedesk.local"].id, "client_user")
        ensure_client_member(db, juniper.id, users["owner_a@demo.practicedesk.local"].id, "accountant")

        ensure_client_member(db, meridian.id, users["acct_meridian@demo.practicedesk.local"].id, "accountant")
        ensure_client_member(db, meridian.id, users["owner_a@demo.practicedesk.local"].id, "accountant")

        ensure_client_member(db, cedar.id, users["acct_cedar@demo.practicedesk.local"].id, "accountant")
        ensure_client_member(db, cedar.id, users["client_cedar@demo.practicedesk.local"].id, "client_user")
        ensure_client_member(db, cedar.id, users["owner_b@demo.practicedesk.local"].id, "accountant")

        # OCR recovery workspace under Firm A for demo files
        ocr_ws = get_or_create_client(db, firm_a.id, "OCR And Recovery Lab")
        ensure_client_member(db, ocr_ws.id, users["owner_a@demo.practicedesk.local"].id, "accountant")
        ensure_client_member(db, ocr_ws.id, users["acct_juniper@demo.practicedesk.local"].id, "accountant")

        db.commit()
        print("Seed complete.")
        print(f"Demo password: {DEMO_PASSWORD}")
        print("Accounts:")
        for email, _, label in USERS:
            print(f"  {label}: {email}")
        print(f"Firm A id={firm_a.id} | Juniper={juniper.id} | Meridian={meridian.id} | OCR={ocr_ws.id}")
        print(f"Firm B id={firm_b.id} | Cedar={cedar.id}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
