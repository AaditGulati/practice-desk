"""Client workspace endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.auth.deps import CurrentUser, DbSession
from app.models.firm import ClientMembership, ClientWorkspace, FirmMembership
from app.models.user import User
from app.schemas.firm import ClientAssign, ClientCreate, ClientMemberOut, ClientOut
from app.services import authz

router = APIRouter(prefix="/api", tags=["clients"])


@router.post(
    "/firms/{firm_id}/clients",
    response_model=ClientOut,
    status_code=status.HTTP_201_CREATED,
)
def create_client(firm_id: str, body: ClientCreate, db: DbSession, user: CurrentUser) -> ClientOut:
    authz.require_firm_admin(db, user, firm_id)
    ws = ClientWorkspace(firm_id=firm_id, name=body.name.strip())
    db.add(ws)
    db.flush()
    # Auto-assign creating admin as accountant on the workspace
    db.add(
        ClientMembership(client_workspace_id=ws.id, user_id=user.id, role="accountant")
    )
    db.commit()
    db.refresh(ws)
    return ClientOut.model_validate(ws)


@router.get("/firms/{firm_id}/clients", response_model=list[ClientOut])
def list_clients(firm_id: str, db: DbSession, user: CurrentUser) -> list[ClientOut]:
    membership = authz.require_firm_member(db, user, firm_id)
    if membership.role in authz.FIRM_ADMIN_ROLES:
        rows = db.scalars(
            select(ClientWorkspace)
            .where(ClientWorkspace.firm_id == firm_id)
            .order_by(ClientWorkspace.name)
        ).all()
    else:
        rows = db.scalars(
            select(ClientWorkspace)
            .join(ClientMembership, ClientMembership.client_workspace_id == ClientWorkspace.id)
            .where(
                ClientWorkspace.firm_id == firm_id,
                ClientMembership.user_id == user.id,
            )
            .order_by(ClientWorkspace.name)
        ).all()
    return [ClientOut.model_validate(r) for r in rows]


@router.get("/firms/{firm_id}/clients/{client_id}", response_model=ClientOut)
def get_client(firm_id: str, client_id: str, db: DbSession, user: CurrentUser) -> ClientOut:
    ws = authz.require_client_access(db, user, firm_id, client_id)
    return ClientOut.model_validate(ws)


@router.post(
    "/firms/{firm_id}/clients/{client_id}/members",
    response_model=ClientMemberOut,
    status_code=status.HTTP_201_CREATED,
)
def assign_user(
    firm_id: str,
    client_id: str,
    body: ClientAssign,
    db: DbSession,
    user: CurrentUser,
) -> ClientMemberOut:
    authz.require_firm_admin(db, user, firm_id)
    authz.require_client_access(db, user, firm_id, client_id)
    target = db.scalar(select(User).where(User.email == body.email.lower()))
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    # Ensure target is a firm member; client users get the restricted firm role
    fm = authz.get_firm_membership(db, target, firm_id)
    if not fm:
        firm_role = "client_user" if body.role == "client_user" else "accountant"
        db.add(FirmMembership(firm_id=firm_id, user_id=target.id, role=firm_role))
    existing = authz.get_client_membership(db, target, client_id)
    if existing:
        raise HTTPException(status_code=409, detail="Already assigned")
    cm = ClientMembership(client_workspace_id=client_id, user_id=target.id, role=body.role)
    db.add(cm)
    db.commit()
    db.refresh(cm)
    return ClientMemberOut(
        id=cm.id,
        user_id=target.id,
        email=target.email,
        full_name=target.full_name,
        role=cm.role,
        created_at=cm.created_at,
    )


@router.get("/firms/{firm_id}/clients/{client_id}/members", response_model=list[ClientMemberOut])
def list_client_members(
    firm_id: str, client_id: str, db: DbSession, user: CurrentUser
) -> list[ClientMemberOut]:
    authz.require_client_access(db, user, firm_id, client_id)
    rows = db.execute(
        select(ClientMembership, User)
        .join(User, User.id == ClientMembership.user_id)
        .where(ClientMembership.client_workspace_id == client_id)
    ).all()
    return [
        ClientMemberOut(
            id=m.id,
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=m.role,
            created_at=m.created_at,
        )
        for m, u in rows
    ]
