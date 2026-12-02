"""Service layer for Documents & Files module B15 (D03 B15, D06 §6, D07 §6)."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import (
    CurrentUser,
    MemberContext,
    check_roles,
    require_active_member,
    require_member,
)
from app.core.clock import Clock
from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.core.pagination import Page, PageParams, build_page, decode_cursor
from app.models.document import Document, DocumentLink
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.user import User
from app.modules.documents.schemas import (
    AvatarUploadResponse,
    DocumentResponse,
    DocumentUrlResponse,
)
from app.modules.documents.storage import (
    AVATARS_BUCKET,
    DOCUMENTS_BUCKET,
    StorageBackend,
    sanitize_and_validate_upload,
    sanitize_filename,
)

_PRIVILEGED_DOC_ROLES = {"owner", "treasurer", "secretary"}
_ADMIN_DOC_ROLES = {"owner", "treasurer"}
_FULL_READ_ROLES = {"owner", "treasurer", "secretary", "auditor"}
_MEMBER_PUBLIC_KINDS = ("group_agreement", "meeting_minutes")
_EVIDENCE_CLEANUP_KINDS = ("payment_evidence", "payout_evidence", "expense_evidence")
_SIGNED_URL_TTL_SECONDS = 60
MAX_PAYMENT_DOCUMENTS = 5


def _to_response(doc: Document) -> DocumentResponse:
    return DocumentResponse(
        id=doc.id,
        group_id=doc.group_id,
        kind=doc.kind,
        original_name=doc.original_name,
        mime=doc.mime,
        size_bytes=doc.size_bytes,
        sha256=doc.sha256,
        uploaded_by=doc.uploaded_by,
        created_at=doc.created_at,
    )


def _bucket_for_kind(kind: str) -> str:
    return AVATARS_BUCKET if kind == "avatar" else DOCUMENTS_BUCKET


class DocumentService:
    def __init__(
        self,
        session: AsyncSession,
        storage: StorageBackend,
        clock: Clock,
        audit: AuditService | None = None,
    ) -> None:
        self.session = session
        self.storage = storage
        self.clock = clock
        self.audit = audit

    async def upload_group_document(
        self,
        group_id: uuid.UUID,
        user: CurrentUser,
        *,
        kind: str,
        filename: str | None,
        content: bytes,
    ) -> DocumentResponse:
        ctx = await require_active_member(group_id, user, self.session)
        if kind != "payment_evidence":
            check_roles(ctx, _PRIVILEGED_DOC_ROLES)

        max_bytes = get_settings().file_max_size_mb * 1024 * 1024
        clean_bytes, mime, ext, sha256 = sanitize_and_validate_upload(
            content, max_bytes=max_bytes, allow_pdf=True
        )
        doc_id = uuid.uuid4()
        storage_path = f"groups/{group_id}/{kind}/{doc_id}.{ext}"

        await self.storage.upload_bytes(DOCUMENTS_BUCKET, storage_path, clean_bytes, mime)

        doc = Document(
            id=doc_id,
            group_id=group_id,
            kind=kind,
            storage_path=storage_path,
            original_name=sanitize_filename(filename),
            mime=mime,
            size_bytes=len(clean_bytes),
            sha256=sha256,
            uploaded_by=user.user_id,
            created_at=self.clock.now(),
        )
        self.session.add(doc)
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="document.uploaded",
                entity_type="document",
                entity_id=doc.id,
                group_id=group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                after={
                    "kind": kind,
                    "mime": mime,
                    "size_bytes": len(clean_bytes),
                    "sha256": sha256,
                },
            )
        return _to_response(doc)

    async def store_generated_document(
        self,
        *,
        group_id: uuid.UUID | None,
        uploaded_by: uuid.UUID,
        kind: str,
        filename: str,
        content: bytes,
        mime: str,
    ) -> Document:
        """Persist a system-generated file such as a PDF receipt or report."""
        doc_id = uuid.uuid4()
        ext = "pdf" if mime == "application/pdf" else "bin"
        prefix = f"groups/{group_id}/{kind}" if group_id else f"system/{kind}"
        storage_path = f"{prefix}/{doc_id}.{ext}"
        bucket = _bucket_for_kind(kind)

        await self.storage.upload_bytes(bucket, storage_path, content, mime)
        doc = Document(
            id=doc_id,
            group_id=group_id,
            kind=kind,
            storage_path=storage_path,
            original_name=sanitize_filename(filename),
            mime=mime,
            size_bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
            uploaded_by=uploaded_by,
            created_at=self.clock.now(),
        )
        self.session.add(doc)
        await self.session.flush()
        return doc

    async def upload_avatar(
        self,
        user: CurrentUser,
        *,
        filename: str | None,
        content: bytes,
    ) -> AvatarUploadResponse:
        max_bytes = get_settings().file_max_size_mb * 1024 * 1024
        clean_bytes, mime, ext, sha256 = sanitize_and_validate_upload(
            content, max_bytes=max_bytes, allow_pdf=False
        )
        db_user = (
            await self.session.execute(select(User).where(User.id == user.user_id))
        ).scalar_one_or_none()
        if db_user is None:
            raise AppError(ErrorCode.NOT_FOUND)

        prev_doc_id = db_user.avatar_document_id
        doc_id = uuid.uuid4()
        storage_path = f"avatars/{user.user_id}/{doc_id}.{ext}"
        await self.storage.upload_bytes(AVATARS_BUCKET, storage_path, clean_bytes, mime)

        now = self.clock.now()
        doc = Document(
            id=doc_id,
            group_id=None,
            kind="avatar",
            storage_path=storage_path,
            original_name=sanitize_filename(filename),
            mime=mime,
            size_bytes=len(clean_bytes),
            sha256=sha256,
            uploaded_by=user.user_id,
            created_at=now,
        )
        self.session.add(doc)
        await self.session.flush()

        db_user.avatar_document_id = doc.id
        if prev_doc_id is not None:
            prev_doc = (
                await self.session.execute(
                    select(Document).where(
                        Document.id == prev_doc_id, Document.deleted_at.is_(None)
                    )
                )
            ).scalar_one_or_none()
            if prev_doc is not None:
                prev_doc.deleted_at = now
                await self.storage.delete_object(AVATARS_BUCKET, prev_doc.storage_path)

        signed_url = await self.storage.create_signed_url(
            AVATARS_BUCKET, storage_path, expires_in=_SIGNED_URL_TTL_SECONDS
        )
        if self.audit:
            await self.audit.log(
                action="user.avatar_updated",
                entity_type="user",
                entity_id=user.user_id,
                actor_user_id=user.user_id,
                after={"avatar_document_id": str(doc.id)},
            )
        return AvatarUploadResponse(document=_to_response(doc), avatar_url=signed_url)

    async def get_avatar_url(self, avatar_document_id: uuid.UUID | None) -> str | None:
        if avatar_document_id is None:
            return None
        doc = (
            await self.session.execute(
                select(Document).where(
                    Document.id == avatar_document_id, Document.deleted_at.is_(None)
                )
            )
        ).scalar_one_or_none()
        if doc is None:
            return None
        return await self.storage.create_signed_url(
            AVATARS_BUCKET, doc.storage_path, expires_in=_SIGNED_URL_TTL_SECONDS
        )

    async def list_group_documents(
        self,
        group_id: uuid.UUID,
        user: CurrentUser,
        *,
        page: PageParams,
        kind: str | None = None,
        entity_type: str | None = None,
        entity_id: uuid.UUID | None = None,
    ) -> Page[DocumentResponse]:
        ctx = await require_member(group_id, user, self.session)

        stmt = select(Document).where(
            Document.group_id == group_id,
            Document.deleted_at.is_(None),
        )
        if kind is not None:
            stmt = stmt.where(Document.kind == kind)
        if entity_type is not None and entity_id is not None:
            stmt = stmt.where(
                exists(
                    select(DocumentLink.document_id).where(
                        DocumentLink.document_id == Document.id,
                        DocumentLink.entity_type == entity_type,
                        DocumentLink.entity_id == entity_id,
                    )
                )
            )

        if ctx.role not in _FULL_READ_ROLES:
            own_payment_link = exists(
                select(DocumentLink.document_id)
                .join(Payment, Payment.id == DocumentLink.entity_id)
                .where(
                    DocumentLink.document_id == Document.id,
                    DocumentLink.entity_type == "payment",
                    Payment.membership_id == ctx.membership_id,
                )
            )
            own_payout_link = exists(
                select(DocumentLink.document_id)
                .join(Payout, Payout.id == DocumentLink.entity_id)
                .where(
                    DocumentLink.document_id == Document.id,
                    DocumentLink.entity_type == "payout",
                    Payout.recipient_membership_id == ctx.membership_id,
                )
            )
            stmt = stmt.where(
                or_(
                    Document.uploaded_by == user.user_id,
                    Document.kind.in_(_MEMBER_PUBLIC_KINDS),
                    own_payment_link,
                    own_payout_link,
                )
            )

        if page.cursor:
            c_created_str, c_id_str = decode_cursor(page.cursor, expected_length=2)
            c_created = datetime.fromisoformat(str(c_created_str))
            c_id = uuid.UUID(str(c_id_str))
            stmt = stmt.where(
                or_(
                    Document.created_at < c_created,
                    and_(Document.created_at == c_created, Document.id < c_id),
                )
            )

        stmt = stmt.order_by(Document.created_at.desc(), Document.id.desc()).limit(page.limit + 1)
        rows = list((await self.session.execute(stmt)).scalars().all())
        return build_page(
            [_to_response(d) for d in rows],
            page.limit,
            lambda d: (d.created_at.isoformat(), str(d.id)),
        )

    async def _load_authorized_document(
        self, document_id: uuid.UUID, user: CurrentUser
    ) -> tuple[Document, MemberContext | None]:
        doc = (
            await self.session.execute(
                select(Document).where(
                    Document.id == document_id,
                    Document.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if doc is None:
            raise AppError(ErrorCode.NOT_FOUND)

        if doc.group_id is None:
            if doc.uploaded_by != user.user_id and not user.is_platform_admin:
                raise AppError(ErrorCode.AUTH_FORBIDDEN)
            return doc, None

        ctx = await require_member(doc.group_id, user, self.session)
        if (
            ctx.role not in _FULL_READ_ROLES
            and doc.uploaded_by != user.user_id
            and doc.kind not in _MEMBER_PUBLIC_KINDS
            and not await self._member_linked_to_document(doc.id, ctx.membership_id)
        ):
            raise AppError(ErrorCode.AUTH_FORBIDDEN)
        return doc, ctx

    async def _member_linked_to_document(
        self, document_id: uuid.UUID, membership_id: uuid.UUID
    ) -> bool:
        payment_hit = (
            await self.session.execute(
                select(DocumentLink.document_id)
                .join(Payment, Payment.id == DocumentLink.entity_id)
                .where(
                    DocumentLink.document_id == document_id,
                    DocumentLink.entity_type == "payment",
                    Payment.membership_id == membership_id,
                )
            )
        ).first()
        if payment_hit is not None:
            return True
        payout_hit = (
            await self.session.execute(
                select(DocumentLink.document_id)
                .join(Payout, Payout.id == DocumentLink.entity_id)
                .where(
                    DocumentLink.document_id == document_id,
                    DocumentLink.entity_type == "payout",
                    Payout.recipient_membership_id == membership_id,
                )
            )
        ).first()
        return payout_hit is not None

    async def get_document(self, document_id: uuid.UUID, user: CurrentUser) -> DocumentResponse:
        doc, _ = await self._load_authorized_document(document_id, user)
        return _to_response(doc)

    async def get_signed_url(
        self, document_id: uuid.UUID, user: CurrentUser
    ) -> DocumentUrlResponse:
        doc, _ = await self._load_authorized_document(document_id, user)
        bucket = _bucket_for_kind(doc.kind)
        url = await self.storage.create_signed_url(
            bucket, doc.storage_path, expires_in=_SIGNED_URL_TTL_SECONDS
        )
        return DocumentUrlResponse(
            document_id=doc.id,
            url=url,
            expires_in=_SIGNED_URL_TTL_SECONDS,
            expires_at=self.clock.now() + timedelta(seconds=_SIGNED_URL_TTL_SECONDS),
        )

    async def delete_document(self, document_id: uuid.UUID, user: CurrentUser) -> None:
        doc, ctx = await self._load_authorized_document(document_id, user)
        if (
            doc.group_id is not None
            and doc.uploaded_by != user.user_id
            and (ctx is None or ctx.role not in _ADMIN_DOC_ROLES)
        ):
            raise AppError(ErrorCode.AUTH_FORBIDDEN)

        locked_payment = (
            await self.session.execute(
                select(Payment.id)
                .join(DocumentLink, DocumentLink.entity_id == Payment.id)
                .where(
                    DocumentLink.document_id == doc.id,
                    DocumentLink.entity_type == "payment",
                    Payment.status == "verified",
                )
            )
        ).first()
        if locked_payment is not None:
            raise AppError(ErrorCode.DOCUMENT_LOCKED)

        locked_payout = (
            await self.session.execute(
                select(Payout.id)
                .join(DocumentLink, DocumentLink.entity_id == Payout.id)
                .where(
                    DocumentLink.document_id == doc.id,
                    DocumentLink.entity_type == "payout",
                    Payout.status == "completed",
                )
            )
        ).first()
        if locked_payout is not None:
            raise AppError(ErrorCode.DOCUMENT_LOCKED)

        doc.deleted_at = self.clock.now()
        await self.storage.delete_object(_bucket_for_kind(doc.kind), doc.storage_path)

        if self.audit:
            await self.audit.log(
                action="document.deleted",
                entity_type="document",
                entity_id=doc.id,
                group_id=doc.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role if ctx else None,
            )

    async def link_documents(
        self,
        document_ids: list[uuid.UUID],
        *,
        group_id: uuid.UUID,
        entity_type: str,
        entity_id: uuid.UUID,
        max_links: int = MAX_PAYMENT_DOCUMENTS,
    ) -> list[DocumentResponse]:
        """Validate ownership/group membership and link documents to an entity."""
        unique_ids = list(dict.fromkeys(document_ids))
        if not unique_ids:
            return []

        existing_count = len(
            (
                await self.session.execute(
                    select(DocumentLink.document_id).where(
                        DocumentLink.entity_type == entity_type,
                        DocumentLink.entity_id == entity_id,
                    )
                )
            ).all()
        )
        docs = list(
            (
                await self.session.execute(
                    select(Document).where(
                        Document.id.in_(unique_ids),
                        Document.group_id == group_id,
                        Document.deleted_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        if len(docs) != len(unique_ids):
            raise AppError(
                ErrorCode.NOT_FOUND,
                message="One or more documents were not found in this group.",
            )

        already_linked = set(
            (
                await self.session.execute(
                    select(DocumentLink.document_id).where(
                        DocumentLink.entity_type == entity_type,
                        DocumentLink.entity_id == entity_id,
                        DocumentLink.document_id.in_(unique_ids),
                    )
                )
            )
            .scalars()
            .all()
        )
        new_count = existing_count + sum(1 for d_id in unique_ids if d_id not in already_linked)
        if new_count > max_links:
            raise AppError(
                ErrorCode.RULE_VIOLATION,
                message=f"At most {max_links} documents may be linked to one {entity_type}.",
            )

        for d_id in unique_ids:
            if d_id not in already_linked:
                self.session.add(
                    DocumentLink(
                        document_id=d_id,
                        entity_type=entity_type,
                        entity_id=entity_id,
                    )
                )
        await self.session.flush()
        return [_to_response(d) for d in docs]


async def cleanup_unlinked_documents(
    session: AsyncSession,
    storage: StorageBackend,
    clock: Clock,
    *,
    older_than_hours: int = 24,
) -> int:
    """Soft-delete and remove orphaned evidence uploads older than ``older_than_hours``."""
    cutoff = clock.now() - timedelta(hours=older_than_hours)
    orphans = list(
        (
            await session.execute(
                select(Document).where(
                    Document.deleted_at.is_(None),
                    Document.kind.in_(_EVIDENCE_CLEANUP_KINDS),
                    Document.created_at < cutoff,
                    ~exists(
                        select(DocumentLink.document_id).where(
                            DocumentLink.document_id == Document.id
                        )
                    ),
                )
            )
        )
        .scalars()
        .all()
    )
    now = clock.now()
    for doc in orphans:
        doc.deleted_at = now
        await storage.delete_object(DOCUMENTS_BUCKET, doc.storage_path)
    if orphans:
        await session.flush()
    return len(orphans)
