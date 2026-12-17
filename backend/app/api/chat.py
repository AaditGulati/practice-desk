"""Chat session and messaging endpoints.

Supports both nested firm/client paths (frontend) and flat /api/chat paths.
"""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.auth.deps import CurrentUser, DbSession
from app.models.chat import ChatMessage, ChatSession, Citation
from app.api.presenters import citation_extras
from app.models.document import Document
from app.retrieval.answer import answer_question
from app.schemas.chat import (
    ChatMessageOut,
    ChatSessionOut,
    CitationOut,
)
from app.services import authz
from app.services import metrics

router = APIRouter(tags=["chat"])


class NestedSessionCreate(BaseModel):
    title: Optional[str] = None
    document_filter: Optional[list[str]] = None


class AskBody(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    document_id: Optional[str] = None
    scope: Optional[str] = None
    session_id: Optional[str] = None


def _message_out(db, message: ChatMessage, cache_status: str | None = None) -> dict:
    cites = db.scalars(select(Citation).where(Citation.message_id == message.id)).all()
    cite_outs = []
    for c in cites:
        doc = db.get(Document, c.document_id)
        chunk_content = c.chunk.content if c.chunk else None
        filename = doc.original_filename if doc else None
        extras = citation_extras(
            db,
            document_id=c.document_id,
            page_number=c.page_number,
            bbox=c.bbox,
            quote=c.quote,
            content=chunk_content,
            filename=filename,
        )
        cite_outs.append(
            CitationOut(
                id=c.id,
                chunk_id=c.chunk_id,
                document_id=c.document_id,
                page_number=c.page_number,
                quote=c.quote,
                content=chunk_content,
                original_filename=filename,
                **extras,
            )
        )
    meta = dict(message.meta or {})
    if cache_status:
        meta["cache_status"] = cache_status
    return {
        "id": message.id,
        "session_id": message.session_id,
        "role": message.role,
        "content": message.content,
        "meta": meta,
        "created_at": message.created_at,
        "citations": [c.model_dump() for c in cite_outs],
        "cache_hit": cache_status == "HIT" if cache_status else meta.get("cache_status") == "HIT",
        "cache_status": cache_status or meta.get("cache_status"),
    }


def _get_or_create_session(
    db,
    user,
    firm_id: str,
    client_id: str,
    session_id: str | None = None,
    document_id: str | None = None,
    title: str | None = None,
) -> ChatSession:
    if session_id:
        session = db.get(ChatSession, session_id)
        if not session or session.client_workspace_id != client_id or session.firm_id != firm_id:
            raise HTTPException(status_code=404, detail="Session not found")
        if session.user_id != user.id:
            raise HTTPException(status_code=403, detail="Forbidden")
        return session

    session = ChatSession(
        firm_id=firm_id,
        client_workspace_id=client_id,
        user_id=user.id,
        title=title or "Workspace chat",
        document_filter=[document_id] if document_id else None,
    )
    db.add(session)
    db.flush()
    return session


async def _ask(
    db,
    user,
    firm_id: str,
    client_id: str,
    body: AskBody,
    session_id: str | None = None,
) -> dict:
    authz.require_client_access(db, user, firm_id, client_id)
    doc_id = body.document_id
    session = _get_or_create_session(
        db, user, firm_id, client_id, session_id=session_id or body.session_id, document_id=doc_id
    )

    user_msg = ChatMessage(session_id=session.id, role="user", content=body.question)
    db.add(user_msg)
    db.flush()

    document_ids = [doc_id] if doc_id else (None if body.scope == "all" else session.document_filter)
    result = await answer_question(
        db,
        firm_id=firm_id,
        client_workspace_id=client_id,
        question=body.question,
        document_ids=document_ids,
    )
    metrics.incr("chat_messages")
    cache_status = getattr(result, "cache_status", None) or (
        "HIT" if getattr(result, "cache_hit", False) else "MISS"
    )

    assistant = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=result.answer,
        meta={
            "used_llm": result.used_llm,
            "evidence_ids": result.evidence_ids,
            "cache_status": cache_status,
        },
    )
    db.add(assistant)
    db.flush()
    for c in result.citations:
        db.add(
            Citation(
                message_id=assistant.id,
                chunk_id=c.chunk_id,
                document_id=c.document_id,
                page_number=c.page_number,
                bbox=c.bbox,
                quote=c.quote,
            )
        )
    db.commit()
    db.refresh(assistant)
    return _message_out(db, assistant, cache_status=cache_status)


# ---- Nested paths used by the React client ----


@router.get("/api/firms/{firm_id}/clients/{client_id}/chat/sessions", response_model=list[ChatSessionOut])
def list_sessions_nested(firm_id: str, client_id: str, db: DbSession, user: CurrentUser):
    authz.require_client_access(db, user, firm_id, client_id)
    rows = db.scalars(
        select(ChatSession)
        .where(
            ChatSession.firm_id == firm_id,
            ChatSession.client_workspace_id == client_id,
            ChatSession.user_id == user.id,
        )
        .order_by(ChatSession.updated_at.desc())
    ).all()
    return [ChatSessionOut.model_validate(r) for r in rows]


@router.post(
    "/api/firms/{firm_id}/clients/{client_id}/chat/sessions",
    response_model=ChatSessionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_session_nested(
    firm_id: str, client_id: str, body: NestedSessionCreate, db: DbSession, user: CurrentUser
):
    authz.require_client_access(db, user, firm_id, client_id)
    session = ChatSession(
        firm_id=firm_id,
        client_workspace_id=client_id,
        user_id=user.id,
        title=body.title or "New chat",
        document_filter=body.document_filter,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return ChatSessionOut.model_validate(session)


@router.get("/api/firms/{firm_id}/clients/{client_id}/chat/sessions/{session_id}/messages")
def list_messages_nested(
    firm_id: str, client_id: str, session_id: str, db: DbSession, user: CurrentUser
):
    authz.require_client_access(db, user, firm_id, client_id)
    session = db.get(ChatSession, session_id)
    if not session or session.firm_id != firm_id or session.client_workspace_id != client_id:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.user_id != user.id:
        raise HTTPException(status_code=403, detail="Forbidden")
    messages = db.scalars(
        select(ChatMessage).where(ChatMessage.session_id == session_id).order_by(ChatMessage.created_at)
    ).all()
    return [_message_out(db, m) for m in messages]


@router.post("/api/firms/{firm_id}/clients/{client_id}/chat/sessions/{session_id}/messages")
async def post_message_nested(
    firm_id: str, client_id: str, session_id: str, body: AskBody, db: DbSession, user: CurrentUser
):
    return await _ask(db, user, firm_id, client_id, body, session_id=session_id)


@router.post("/api/firms/{firm_id}/clients/{client_id}/chat")
async def ask_nested(firm_id: str, client_id: str, body: AskBody, db: DbSession, user: CurrentUser):
    return await _ask(db, user, firm_id, client_id, body)


# ---- Flat paths (LLD / alternate clients) ----


@router.post("/api/chat/sessions", response_model=ChatSessionOut, status_code=status.HTTP_201_CREATED)
def create_session_flat(body: dict, db: DbSession, user: CurrentUser):
    firm_id = body.get("firm_id")
    client_id = body.get("client_workspace_id") or body.get("client_id")
    if not firm_id or not client_id:
        raise HTTPException(status_code=400, detail="firm_id and client_workspace_id required")
    authz.require_client_access(db, user, firm_id, client_id)
    session = ChatSession(
        firm_id=firm_id,
        client_workspace_id=client_id,
        user_id=user.id,
        title=body.get("title") or "New chat",
        document_filter=body.get("document_filter"),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return ChatSessionOut.model_validate(session)
