"""DocumentService: B15 — file upload, validation, signed URLs, deletion (D03 B15, D06 §6).

Storage backend is abstracted through ``StorageBackend`` so tests can inject a fake.
The real backend wraps the Supabase storage service-role client.
"""

from __future__ import annotations

import hashlib
import uuid
from abc import ABC, abstractmethod
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import CurrentUser, MemberContext, check_roles
from app.core.errors import AppError, ErrorCode
from app.models.document import Document, DocumentLink
from app.modules.documents.schemas import DocumentResponse, DocumentUrlResponse

# ──────────────────────────────────────────────────────────────────
# Allowed MIME types and magic bytes (D03 B15)
# ──────────────────────────────────────────────────────────────────

MAX_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB

_ALLOWED: dict[str, tuple[str, bytes]] = {
    # mime -> (extension, magic prefix)
    "image/jpeg": ("jpg", b"\xff\xd8\xff"),
    "image/png": ("png", b"\x89PNG"),
    "image/webp": ("webp", b"RIFF"),  # checked alongside bytes[8:12] == b"WEBP"
    "application/pdf": ("pdf", b"%PDF"),
}


def _check_file(data: bytes, declared_mime: str) -> None:
    """Raise FILE_TYPE_NOT_ALLOWED if magic bytes don't match the declared MIME."""
    if declared_mime not in _ALLOWED:
        raise AppError(
            ErrorCode.FILE_TYPE_NOT_ALLOWED,
            message=f"MIME type '{declared_mime}' is not allowed.",
        )
    _ext, magic = _ALLOWED[declared_mime]
    if not data[: len(magic)].startswith(magic):
        raise AppError(
            ErrorCode.FILE_TYPE_NOT_ALLOWED,
            message="File content does not match its declared type.",
        )
    # Extra check for WebP
    if declared_mime == "image/webp" and data[8:12] != b"WEBP":
        raise AppError(
            ErrorCode.FILE_TYPE_NOT_ALLOWED,
            message="File content does not match its declared type.",
        )


# ──────────────────────────────────────────────────────────────────
# Storage backend abstraction
# ──────────────────────────────────────────────────────────────────


class StorageBackend(ABC):
    """Abstract file storage.  Real implementation uses Supabase service-role key."""

    @abstractmethod
    async def upload(self, path: str, data: bytes, mime: str) -> None: ...

    @abstractmethod
    async def signed_url(self, path: str, expires_in: int = 60) -> str: ...

    @abstractmethod
    async def delete(self, path: str) -> None: ...


class LocalStorageBackend(StorageBackend):
    """Stub used in tests and local dev (stores nothing, returns fake URLs)."""

    async def upload(self, path: str, data: bytes, mime: str) -> None:
        pass  # no-op in test/local

    async def signed_url(self, path: str, expires_in: int = 60) -> str:
        return f"http://localhost/storage/{path}?signed=fake&expires={expires_in}"

    async def delete(self, path: str) -> None:
        pass


# ──────────────────────────────────────────────────────────────────
# Service
# ──────────────────────────────────────────────────────────────────


class DocumentService:
    def __init__(
        self,
        session: AsyncSession,
        storage: StorageBackend,
        audit: AuditService | None = None,
    ) -> None:
        self.session = session
        self.storage = storage
        self.audit = audit

    async def upload_document(
        self,
        *,
        group_id: uuid.UUID,
        kind: str,
        data: bytes,
        mime: str,
        original_name: str | None,
        user: CurrentUser,
        ctx: MemberContext,
    ) -> DocumentResponse:
        """Validate, hash, store and record a document."""
        # Size check
        if len(data) > MAX_SIZE_BYTES:
            raise AppError(ErrorCode.FILE_TOO_LARGE, message="File exceeds the 10 MB limit.")

        # Magic-byte check (anti-spoofing)
        _check_file(data, mime)

        # Permission check — basic: active member for payment_evidence; officers for others
        _officer_roles = {"owner", "treasurer"}
        _all_roles = {"owner", "treasurer", "secretary", "member", "auditor"}

        if kind == "payment_evidence":
            check_roles(ctx, _all_roles)
        elif kind in ("payout_evidence", "expense_evidence"):
            check_roles(ctx, _officer_roles)
        elif kind in ("meeting_minutes", "group_agreement"):
            check_roles(ctx, {"owner", "secretary"})
        else:
            check_roles(ctx, _officer_roles)

        # Compute SHA-256
        sha256 = hashlib.sha256(data).hexdigest()

        # Storage path: groups/{group_id}/{kind}/{uuid}.{ext}
        ext = _ALLOWED[mime][0]
        doc_id = uuid.uuid4()
        storage_path = f"groups/{group_id}/{kind}/{doc_id}.{ext}"

        await self.storage.upload(storage_path, data, mime)

        doc = Document(
            id=doc_id,
            group_id=group_id,
            kind=kind,
            storage_path=storage_path,
            original_name=original_name,
            mime=mime,
            size_bytes=len(data),
            sha256=sha256,
            uploaded_by=user.user_id,
        )
        self.session.add(doc)
        await self.session.flush()

        if self.audit:
            await self.audit.record(
                group_id=group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                action="document.uploaded",
                entity_type="document",
                entity_id=doc.id,
                after={"kind": kind, "size_bytes": len(data), "mime": mime},
            )

        return DocumentResponse.model_validate(doc)

    async def get_signed_url(
        self,
        document_id: uuid.UUID,
        user: CurrentUser,
        ctx: MemberContext,
    ) -> DocumentUrlResponse:
        doc = await self._get_doc(document_id)
        # Cross-group guard
        if doc.group_id and doc.group_id != ctx.group_id:
            raise AppError(ErrorCode.NOT_FOUND)
        url = await self.storage.signed_url(doc.storage_path, expires_in=60)
        return DocumentUrlResponse(url=url, expires_in_seconds=60)

    async def list_documents(
        self, group_id: uuid.UUID, kind: str | None = None
    ) -> list[Document]:
        q = select(Document).where(
            Document.group_id == group_id, Document.deleted_at.is_(None)
        )
        if kind:
            q = q.where(Document.kind == kind)
        q = q.order_by(Document.created_at.desc())
        res = await self.session.execute(q)
        return list(res.scalars().all())

    async def get_document(self, document_id: uuid.UUID, ctx: MemberContext) -> Document:
        doc = await self._get_doc(document_id)
        if doc.group_id and doc.group_id != ctx.group_id:
            raise AppError(ErrorCode.NOT_FOUND)
        return doc

    async def delete_document(
        self,
        document_id: uuid.UUID,
        user: CurrentUser,
        ctx: MemberContext,
    ) -> None:
        doc = await self._get_doc(document_id)
        if doc.group_id and doc.group_id != ctx.group_id:
            raise AppError(ErrorCode.NOT_FOUND)

        # Guard: only uploader or owner; not if linked to verified payment, etc.
        is_uploader = doc.uploaded_by == user.user_id
        is_owner = ctx.role == "owner"
        if not (is_uploader or is_owner):
            raise AppError(ErrorCode.AUTH_FORBIDDEN)

        # Check for active document links (DOCUMENT_LOCKED)
        link_res = await self.session.execute(
            select(DocumentLink).where(DocumentLink.document_id == document_id).limit(1)
        )
        if link_res.scalar_one_or_none() is not None:
            raise AppError(
                ErrorCode.DOCUMENT_LOCKED,
                message="This document is linked to a record and cannot be deleted.",
            )

        doc.deleted_at = datetime.now(UTC)
        await self.session.flush()

        if self.audit:
            await self.audit.record(
                group_id=doc.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                action="document.deleted",
                entity_type="document",
                entity_id=doc.id,
            )

    async def link_document(
        self, document_id: uuid.UUID, entity_type: str, entity_id: uuid.UUID
    ) -> None:
        """Create a document_links row."""
        link = DocumentLink(
            document_id=document_id, entity_type=entity_type, entity_id=entity_id
        )
        self.session.add(link)
        await self.session.flush()

    # ── internal ──

    async def _get_doc(self, document_id: uuid.UUID) -> Document:
        res = await self.session.execute(
            select(Document).where(Document.id == document_id, Document.deleted_at.is_(None))
        )
        doc = res.scalar_one_or_none()
        if doc is None:
            raise AppError(ErrorCode.NOT_FOUND, message="Document not found.")
        return doc
