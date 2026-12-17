"""Firm and client workspace schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


def _email(v: str) -> str:
    email = v.strip().lower()
    if "@" not in email or "." not in email.split("@", 1)[-1]:
        raise ValueError("Invalid email address")
    return email


class FirmCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class FirmOut(BaseModel):
    id: str
    name: str
    created_at: datetime
    role: Optional[str] = None

    model_config = {"from_attributes": True}


class MemberAdd(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: str = Field(pattern="^(owner|admin|accountant)$")

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, v: str) -> str:
        return _email(v)


class MemberOut(BaseModel):
    id: str
    user_id: str
    email: str
    full_name: Optional[str] = None
    role: str
    created_at: datetime


class ClientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class ClientOut(BaseModel):
    id: str
    firm_id: str
    name: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ClientAssign(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: str = Field(pattern="^(accountant|client_user)$")

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, v: str) -> str:
        return _email(v)


class ClientMemberOut(BaseModel):
    id: str
    user_id: str
    email: str
    full_name: Optional[str] = None
    role: str
    created_at: datetime
