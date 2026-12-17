"""FastAPI dependencies for authentication."""

from __future__ import annotations

from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import service as auth_service
from app.core.config import get_settings
from app.core.database import get_db
from app.models.user import User

settings = get_settings()


def get_current_user(
    db: Annotated[Session, Depends(get_db)],
    pd_session: Annotated[str | None, Cookie(alias=settings.SESSION_COOKIE_NAME)] = None,
) -> User:
    user = auth_service.get_user_by_session_token(db, pd_session)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    return user


def get_optional_user(
    db: Annotated[Session, Depends(get_db)],
    pd_session: Annotated[str | None, Cookie(alias=settings.SESSION_COOKIE_NAME)] = None,
) -> User | None:
    return auth_service.get_user_by_session_token(db, pd_session)


CurrentUser = Annotated[User, Depends(get_current_user)]
DbSession = Annotated[Session, Depends(get_db)]
