"""API router for Documents & Files module B15 (D03 B15)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Request, Response, UploadFile, status

from app.core.audit import AuditService
from app.core.auth import AuthUser
from app.core.clock import Clock, get_clock
from app.core.database import DbSession
from app.core.pagination import Page, PageParamsDep
from app.modules.documents.schemas import (
    AvatarUploadResponse,
    DocumentResponse,
    DocumentUrlResponse,
    UploadableDocumentKind,
)
from app.modules.documents.service import DocumentService
from app.modules.documents.storage import get_storage_backend

router = APIRouter(tags=["documents"])


def get_document_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> DocumentService:
    storage = get_storage_backend()
    audit = AuditService(session, request)
    return DocumentService(session, storage, clock, audit)


DocumentServiceDep = Annotated[DocumentService, Depends(get_document_service)]


@router.post(
    "/groups/{group_id}/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_group_document(
    group_id: uuid.UUID,
    user: AuthUser,
    service: DocumentServiceDep,
    kind: Annotated[UploadableDocumentKind, Form()],
    file: Annotated[UploadFile, File()],
) -> DocumentResponse:
    """Upload a sanitized image or PDF document for a group (D03 B15)."""
    content = await file.read()
    return await service.upload_group_document(
        group_id,
        user,
        kind=kind,
        filename=file.filename,
        content=content,
    )


@router.get("/groups/{group_id}/documents", response_model=Page[DocumentResponse])
async def list_group_documents(
    group_id: uuid.UUID,
    user: AuthUser,
    page: PageParamsDep,
    service: DocumentServiceDep,
    kind: str | None = None,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
) -> Page[DocumentResponse]:
    """List group documents visible to the caller (cursor paginated)."""
    return await service.list_group_documents(
        group_id,
        user,
        page=page,
        kind=kind,
        entity_type=entity_type,
        entity_id=entity_id,
    )


@router.get("/documents/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: uuid.UUID,
    user: AuthUser,
    service: DocumentServiceDep,
) -> DocumentResponse:
    """Get document metadata."""
    return await service.get_document(document_id, user)


@router.get("/documents/{document_id}/url", response_model=DocumentUrlResponse)
async def get_document_url(
    document_id: uuid.UUID,
    user: AuthUser,
    service: DocumentServiceDep,
) -> DocumentUrlResponse:
    """Mint a 60-second short-lived signed download URL (D07 §6)."""
    return await service.get_signed_url(document_id, user)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: uuid.UUID,
    user: AuthUser,
    service: DocumentServiceDep,
) -> Response:
    """Delete an unlinked/unlocked document."""
    await service.delete_document(document_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/me/avatar", response_model=AvatarUploadResponse)
async def upload_my_avatar(
    user: AuthUser,
    service: DocumentServiceDep,
    file: Annotated[UploadFile, File()],
) -> AvatarUploadResponse:
    """Upload or replace the current user's avatar image."""
    content = await file.read()
    return await service.upload_avatar(user, filename=file.filename, content=content)
