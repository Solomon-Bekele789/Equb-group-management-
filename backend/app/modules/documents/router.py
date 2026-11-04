"""API router for Documents module B15 (D03 B15)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile

from app.core.audit import AuditService
from app.core.auth import AuthUser, require_member
from app.core.database import DbSession
from app.modules.documents.schemas import (
    DocumentListResponse,
    DocumentResponse,
    DocumentUrlResponse,
)
from app.modules.documents.service import DocumentService, LocalStorageBackend

router = APIRouter(tags=["documents"])


def _get_service(session: DbSession, request: Request) -> DocumentService:
    # In production, replace LocalStorageBackend with SupabaseStorageBackend
    storage = LocalStorageBackend()
    return DocumentService(session, storage, AuditService(session, request))


# ──────────────────────────────────────────────────────────────────
# POST /groups/{id}/documents
# ──────────────────────────────────────────────────────────────────


@router.post("/groups/{id}/documents", response_model=DocumentResponse, status_code=201)
async def upload_document(
    id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    service: Annotated[DocumentService, Depends(_get_service)],
    file: Annotated[UploadFile, File(...)],
    kind: Annotated[str, Form(...)],
) -> DocumentResponse:
    """Upload a document (evidence, minutes, agreement, avatar)."""
    ctx = await require_member(id, user, session)
    data = await file.read()
    mime = file.content_type or "application/octet-stream"
    return await service.upload_document(
        group_id=id,
        kind=kind,
        data=data,
        mime=mime,
        original_name=file.filename,
        user=user,
        ctx=ctx,
    )


# ──────────────────────────────────────────────────────────────────
# GET /groups/{id}/documents
# ──────────────────────────────────────────────────────────────────


@router.get("/groups/{id}/documents", response_model=DocumentListResponse)
async def list_documents(
    id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    service: Annotated[DocumentService, Depends(_get_service)],
    kind: Annotated[str | None, Query()] = None,
) -> DocumentListResponse:
    await require_member(id, user, session)
    docs = await service.list_documents(id, kind=kind)
    return DocumentListResponse(items=[DocumentResponse.model_validate(d) for d in docs])


# ──────────────────────────────────────────────────────────────────
# GET /documents/{id}
# ──────────────────────────────────────────────────────────────────


@router.get("/documents/{id}", response_model=DocumentResponse)
async def get_document(
    id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    service: Annotated[DocumentService, Depends(_get_service)],
) -> DocumentResponse:
    from sqlalchemy import select

    from app.models.document import Document

    res = await session.execute(select(Document).where(Document.id == id))
    doc = res.scalar_one_or_none()
    if doc is None:
        from app.core.errors import AppError, ErrorCode

        raise AppError(ErrorCode.NOT_FOUND)
    if doc.group_id:
        ctx = await require_member(doc.group_id, user, session)
        doc2 = await service.get_document(id, ctx)
    else:
        doc2 = doc
    return DocumentResponse.model_validate(doc2)


# ──────────────────────────────────────────────────────────────────
# GET /documents/{id}/url
# ──────────────────────────────────────────────────────────────────


@router.get("/documents/{id}/url", response_model=DocumentUrlResponse)
async def get_document_url(
    id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    service: Annotated[DocumentService, Depends(_get_service)],
) -> DocumentUrlResponse:
    from sqlalchemy import select

    from app.models.document import Document

    res = await session.execute(select(Document).where(Document.id == id))
    doc = res.scalar_one_or_none()
    if doc is None:
        from app.core.errors import AppError, ErrorCode

        raise AppError(ErrorCode.NOT_FOUND)
    ctx = await require_member(doc.group_id or id, user, session)
    return await service.get_signed_url(id, user, ctx)


# ──────────────────────────────────────────────────────────────────
# DELETE /documents/{id}
# ──────────────────────────────────────────────────────────────────


@router.delete("/documents/{id}", status_code=204)
async def delete_document(
    id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    service: Annotated[DocumentService, Depends(_get_service)],
) -> None:
    from sqlalchemy import select

    from app.models.document import Document

    res = await session.execute(select(Document).where(Document.id == id))
    doc = res.scalar_one_or_none()
    if doc is None:
        from app.core.errors import AppError, ErrorCode

        raise AppError(ErrorCode.NOT_FOUND)
    ctx = await require_member(doc.group_id or id, user, session)
    await service.delete_document(id, user, ctx)
