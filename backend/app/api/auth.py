"""Auth endpoints."""

from __future__ import annotations

from typing import Annotated, Optional

from fastapi import APIRouter, Cookie, Response

from app.auth import service as auth_service
from app.auth.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.schemas.auth import LoginRequest, RegisterRequest, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])
settings = get_settings()


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=not settings.is_development,
        max_age=settings.SESSION_TTL_HOURS * 3600,
        path="/",
    )


@router.post("/register", response_model=UserOut)
def register(body: RegisterRequest, db: DbSession, response: Response) -> UserOut:
    user = auth_service.register_user(db, body.email, body.password, body.full_name)
    token, _ = auth_service.create_session(db, user)
    _set_session_cookie(response, token)
    return UserOut.model_validate(user)


@router.post("/login", response_model=UserOut)
def login(body: LoginRequest, db: DbSession, response: Response) -> UserOut:
    user = auth_service.authenticate_user(db, body.email, body.password)
    token, _ = auth_service.create_session(db, user)
    _set_session_cookie(response, token)
    return UserOut.model_validate(user)


@router.post("/logout")
def logout(
    db: DbSession,
    response: Response,
    pd_session: Annotated[Optional[str], Cookie(alias=settings.SESSION_COOKIE_NAME)] = None,
) -> dict:
    auth_service.revoke_session(db, pd_session)
    response.delete_cookie(settings.SESSION_COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
