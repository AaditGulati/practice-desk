"""Firm management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import CurrentUser, DbSession
from app.models.firm import Firm, FirmMembership
from app.models.user import User
from app.schemas.firm import FirmCreate, FirmOut, MemberAdd, MemberOut
from app.services import authz

router = APIRouter(prefix="/api/firms", tags=["firms"])


@router.post("", response_model=FirmOut, status_code=status.HTTP_201_CREATED)
def create_firm(body: FirmCreate, db: DbSession, user: CurrentUser) -> FirmOut:
    firm = Firm(name=body.name.strip())
    db.add(firm)
    db.flush()
    db.add(FirmMembership(firm_id=firm.id, user_id=user.id, role="owner"))
    db.commit()
    db.refresh(firm)
    return FirmOut(id=firm.id, name=firm.name, created_at=firm.created_at, role="owner")


@router.get("", response_model=list[FirmOut])
def list_my_firms(db: DbSession, user: CurrentUser) -> list[FirmOut]:
    rows = db.execute(
        select(Firm, FirmMembership.role)
        .join(FirmMembership, FirmMembership.firm_id == Firm.id)
        .where(FirmMembership.user_id == user.id)
        .order_by(Firm.created_at.desc())
    ).all()
    return [
        FirmOut(id=f.id, name=f.name, created_at=f.created_at, role=role) for f, role in rows
    ]


@router.get("/{firm_id}", response_model=FirmOut)
def get_firm(firm_id: str, db: DbSession, user: CurrentUser) -> FirmOut:
    membership = authz.require_firm_member(db, user, firm_id)
    firm = authz.require_firm(db, firm_id)
    return FirmOut(id=firm.id, name=firm.name, created_at=firm.created_at, role=membership.role)


@router.get("/{firm_id}/members", response_model=list[MemberOut])
def list_members(firm_id: str, db: DbSession, user: CurrentUser) -> list[MemberOut]:
    membership = authz.require_firm_member(db, user, firm_id)
    if membership.role == "client_user":
        raise HTTPException(status_code=403, detail="Client users cannot list firm staff")
    rows = db.execute(
        select(FirmMembership, User)
        .join(User, User.id == FirmMembership.user_id)
        .where(FirmMembership.firm_id == firm_id)
        .order_by(FirmMembership.created_at)
    ).all()
    return [
        MemberOut(
            id=m.id,
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=m.role,
            created_at=m.created_at,
        )
        for m, u in rows
    ]


@router.post("/{firm_id}/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
def add_member(firm_id: str, body: MemberAdd, db: DbSession, user: CurrentUser) -> MemberOut:
    authz.require_firm_admin(db, user, firm_id)
    target = db.scalar(select(User).where(User.email == body.email.lower()))
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    existing = authz.get_firm_membership(db, target, firm_id)
    if existing:
        raise HTTPException(status_code=409, detail="User already a firm member")
    m = FirmMembership(firm_id=firm_id, user_id=target.id, role=body.role)
    db.add(m)
    db.commit()
    db.refresh(m)
    return MemberOut(
        id=m.id,
        user_id=target.id,
        email=target.email,
        full_name=target.full_name,
        role=m.role,
        created_at=m.created_at,
    )
