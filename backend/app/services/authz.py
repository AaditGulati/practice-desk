"""Authorization helpers — never trust client-supplied firm_id without checks."""

from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.firm import ClientMembership, ClientWorkspace, Firm, FirmMembership
from app.models.user import User

FIRM_ADMIN_ROLES = {"owner", "admin"}


def get_firm_membership(db: Session, user: User, firm_id: str) -> FirmMembership | None:
    return db.scalar(
        select(FirmMembership).where(
            FirmMembership.firm_id == firm_id,
            FirmMembership.user_id == user.id,
        )
    )


def require_firm_member(db: Session, user: User, firm_id: str) -> FirmMembership:
    membership = get_firm_membership(db, user, firm_id)
    if not membership:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member of this firm")
    return membership


def require_firm_admin(db: Session, user: User, firm_id: str) -> FirmMembership:
    membership = require_firm_member(db, user, firm_id)
    if membership.role not in FIRM_ADMIN_ROLES:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Firm admin required")
    return membership


def get_client_membership(db: Session, user: User, client_workspace_id: str) -> ClientMembership | None:
    return db.scalar(
        select(ClientMembership).where(
            ClientMembership.client_workspace_id == client_workspace_id,
            ClientMembership.user_id == user.id,
        )
    )


def require_client_access(
    db: Session,
    user: User,
    firm_id: str,
    client_workspace_id: str,
) -> ClientWorkspace:
    """Firm owner/admin can access all firm clients; accountants only assigned; client_user only own."""
    firm_membership = require_firm_member(db, user, firm_id)

    workspace = db.scalar(
        select(ClientWorkspace).where(
            ClientWorkspace.id == client_workspace_id,
            ClientWorkspace.firm_id == firm_id,
        )
    )
    if not workspace:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client workspace not found")

    if firm_membership.role in FIRM_ADMIN_ROLES:
        return workspace

    client_membership = get_client_membership(db, user, client_workspace_id)
    if not client_membership:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No access to this client workspace")
    return workspace


def require_firm(db: Session, firm_id: str) -> Firm:
    firm = db.get(Firm, firm_id)
    if not firm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Firm not found")
    return firm
