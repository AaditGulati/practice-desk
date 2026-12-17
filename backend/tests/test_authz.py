"""Authorization isolation across firms and clients."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient


def _create_firm(client: TestClient, name: str = "Firm") -> dict:
    r = client.post("/api/firms", json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


def test_cross_firm_denied(client, register_user):
    register_user(email="owner-a@example.com")
    firm_a = _create_firm(client, "Firm A")

    # second user
    client.post("/api/auth/logout")
    register_user(email="owner-b@example.com")
    firm_b = _create_firm(client, "Firm B")

    r = client.get(f"/api/firms/{firm_a['id']}")
    assert r.status_code == 403

    r = client.post(
        f"/api/firms/{firm_a['id']}/clients",
        json={"name": "Should Fail"},
    )
    assert r.status_code == 403

    # own firm works
    r = client.get(f"/api/firms/{firm_b['id']}")
    assert r.status_code == 200


def test_accountant_only_assigned_clients(client, register_user, db):
    from app.core.security import hash_password
    from app.models.firm import ClientMembership, ClientWorkspace, Firm, FirmMembership
    from app.models.user import User

    owner = register_user(email="admin@example.com")
    firm = _create_firm(client, "Acme")
    c1 = client.post(f"/api/firms/{firm['id']}/clients", json={"name": "Client One"}).json()
    c2 = client.post(f"/api/firms/{firm['id']}/clients", json={"name": "Client Two"}).json()

    # Create accountant user directly + memberships
    acct = User(
        id=str(uuid.uuid4()),
        email="acct@example.com",
        password_hash=hash_password("password123"),
        full_name="Acct",
    )
    db.add(acct)
    db.flush()
    db.add(FirmMembership(firm_id=firm["id"], user_id=acct.id, role="accountant"))
    db.add(ClientMembership(client_workspace_id=c1["id"], user_id=acct.id, role="accountant"))
    db.commit()

    client.post("/api/auth/logout")
    r = client.post(
        "/api/auth/login",
        json={"email": "acct@example.com", "password": "password123"},
    )
    assert r.status_code == 200

    listed = client.get(f"/api/firms/{firm['id']}/clients").json()
    ids = {c["id"] for c in listed}
    assert c1["id"] in ids
    assert c2["id"] not in ids

    r = client.get(f"/api/firms/{firm['id']}/clients/{c2['id']}")
    assert r.status_code == 403
