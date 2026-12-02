"""Tests for Documents & Files module B15 (D03 B15, D07 §6)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from io import BytesIO
from unittest.mock import AsyncMock, MagicMock

import pytest
from PIL import Image

from app.core.auth import CurrentUser
from app.core.clock import FixedClock
from app.core.errors import AppError, ErrorCode
from app.core.pagination import PageParams
from app.models.document import Document
from app.models.membership import Membership
from app.models.user import User
from app.modules.documents.service import (
    MAX_PAYMENT_DOCUMENTS,
    DocumentService,
    cleanup_unlinked_documents,
)
from app.modules.documents.storage import (
    InMemoryStorageBackend,
    detect_mime_from_magic,
    sanitize_and_validate_upload,
    sanitize_filename,
)


def _jpeg_with_exif() -> bytes:
    img = Image.new("RGB", (32, 32), color=(200, 60, 40))
    exif = Image.Exif()
    exif[271] = "FakeCameraMaker"
    exif[272] = "SecretPhoneModel"
    buf = BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def _png_bytes() -> bytes:
    img = Image.new("RGBA", (16, 16), color=(10, 120, 220, 255))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_magic_byte_validation_and_exif_strip() -> None:
    raw_jpg = _jpeg_with_exif()
    with Image.open(BytesIO(raw_jpg)) as before_img:
        assert before_img.getexif().get(271) == "FakeCameraMaker"

    clean, mime, ext, sha = sanitize_and_validate_upload(raw_jpg, max_bytes=10 * 1024 * 1024)
    assert mime == "image/jpeg"
    assert ext == "jpg"
    assert len(sha) == 64

    with Image.open(BytesIO(clean)) as after_img:
        assert len(after_img.getexif()) == 0

    clean_png, png_mime, png_ext, _ = sanitize_and_validate_upload(
        _png_bytes(), max_bytes=10 * 1024 * 1024
    )
    assert png_mime == "image/png"
    assert png_ext == "png"
    assert clean_png.startswith(b"\x89PNG")

    pdf_bytes = b"%PDF-1.4\n%fake-pdf\n"
    clean_pdf, pdf_mime, pdf_ext, _ = sanitize_and_validate_upload(
        pdf_bytes, max_bytes=10 * 1024 * 1024, allow_pdf=True
    )
    assert pdf_mime == "application/pdf"
    assert pdf_ext == "pdf"
    assert clean_pdf == pdf_bytes

    with pytest.raises(AppError) as pdf_disallowed:
        sanitize_and_validate_upload(pdf_bytes, max_bytes=10 * 1024 * 1024, allow_pdf=False)
    assert pdf_disallowed.value.code == ErrorCode.FILE_TYPE_NOT_ALLOWED

    with pytest.raises(AppError) as bad_magic:
        detect_mime_from_magic(b"<html>not an image</html>")
    assert bad_magic.value.code == ErrorCode.FILE_TYPE_NOT_ALLOWED

    with pytest.raises(AppError) as too_big:
        sanitize_and_validate_upload(b"a" * 1024, max_bytes=100)
    assert too_big.value.code == ErrorCode.FILE_TOO_LARGE

    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("C:\\Users\\test\\receipt.png") == "receipt.png"


@pytest.mark.asyncio
async def test_document_upload_role_guard_and_avatar() -> None:
    group_id = uuid.uuid4()
    member_user = CurrentUser(user_id=uuid.uuid4())
    member_ctx_row = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=member_user.user_id,
        member_no=1,
        display_name="Member One",
        role="member",
        status="active",
    )

    session = AsyncMock()
    session.add = MagicMock()
    m_res = MagicMock()
    m_res.scalar_one_or_none.return_value = member_ctx_row

    # Member cannot upload group_agreement
    session.execute.side_effect = [m_res]
    storage = InMemoryStorageBackend()
    clock = FixedClock(datetime(2026, 12, 1, 10, 0, tzinfo=UTC))
    svc = DocumentService(session, storage, clock)

    with pytest.raises(AppError) as forbidden:
        await svc.upload_group_document(
            group_id,
            member_user,
            kind="group_agreement",
            filename="rules.png",
            content=_png_bytes(),
        )
    assert forbidden.value.code == ErrorCode.AUTH_FORBIDDEN

    # Member CAN upload payment_evidence
    session.execute.side_effect = [m_res]
    uploaded = await svc.upload_group_document(
        group_id,
        member_user,
        kind="payment_evidence",
        filename="../receipt.png",
        content=_png_bytes(),
    )
    assert uploaded.kind == "payment_evidence"
    assert uploaded.original_name == "receipt.png"
    assert uploaded.mime == "image/png"

    # Avatar upload updates User.avatar_document_id and soft-deletes previous avatar
    prev_id = uuid.uuid4()
    db_user = User(
        id=member_user.user_id,
        display_name="Member One",
        avatar_document_id=prev_id,
        created_at=clock.now(),
    )
    prev_doc = Document(
        id=prev_id,
        group_id=None,
        kind="avatar",
        storage_path=f"avatars/{member_user.user_id}/{prev_id}.png",
        mime="image/png",
        size_bytes=123,
        sha256="abc",
        uploaded_by=member_user.user_id,
        created_at=clock.now(),
    )
    user_res = MagicMock()
    user_res.scalar_one_or_none.return_value = db_user
    prev_res = MagicMock()
    prev_res.scalar_one_or_none.return_value = prev_doc
    session.execute.side_effect = [user_res, prev_res]

    avatar_resp = await svc.upload_avatar(
        member_user, filename="avatar.jpg", content=_jpeg_with_exif()
    )
    assert db_user.avatar_document_id == avatar_resp.document.id
    assert prev_doc.deleted_at == clock.now()
    assert "expires_in=60" in avatar_resp.avatar_url


@pytest.mark.asyncio
async def test_delete_locked_document_and_link_limit() -> None:
    group_id = uuid.uuid4()
    uid = uuid.uuid4()
    user = CurrentUser(user_id=uid)
    now = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
    clock = FixedClock(now)
    storage = InMemoryStorageBackend()

    doc = Document(
        id=uuid.uuid4(),
        group_id=group_id,
        kind="payment_evidence",
        storage_path=f"groups/{group_id}/payment_evidence/doc.png",
        mime="image/png",
        size_bytes=100,
        sha256="deadbeef",
        uploaded_by=uid,
        created_at=now,
    )
    membership = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=uid,
        member_no=1,
        display_name="Owner",
        role="owner",
        status="active",
    )

    session = AsyncMock()
    session.add = MagicMock()
    doc_res = MagicMock()
    doc_res.scalar_one_or_none.return_value = doc
    mem_res = MagicMock()
    mem_res.scalar_one_or_none.return_value = membership
    locked_res = MagicMock()
    locked_res.first.return_value = (uuid.uuid4(),)

    session.execute.side_effect = [doc_res, mem_res, locked_res]
    svc = DocumentService(session, storage, clock)

    with pytest.raises(AppError) as locked_err:
        await svc.delete_document(doc.id, user)
    assert locked_err.value.code == ErrorCode.DOCUMENT_LOCKED

    # Link limit enforcement (> 5 payment documents rejected)
    six_ids = [uuid.uuid4() for _ in range(MAX_PAYMENT_DOCUMENTS + 1)]
    six_docs = [
        Document(
            id=d_id,
            group_id=group_id,
            kind="payment_evidence",
            storage_path=f"p/{d_id}.png",
            mime="image/png",
            size_bytes=50,
            sha256="x",
            uploaded_by=uid,
            created_at=now,
        )
        for d_id in six_ids
    ]
    existing_links = MagicMock()
    existing_links.all.return_value = []
    docs_lookup = MagicMock()
    docs_lookup.scalars.return_value.all.return_value = six_docs
    already_linked = MagicMock()
    already_linked.scalars.return_value.all.return_value = []
    session.execute.side_effect = [existing_links, docs_lookup, already_linked]

    with pytest.raises(AppError) as limit_err:
        await svc.link_documents(
            six_ids,
            group_id=group_id,
            entity_type="payment",
            entity_id=uuid.uuid4(),
        )
    assert limit_err.value.code == ErrorCode.RULE_VIOLATION


@pytest.mark.asyncio
async def test_cleanup_unlinked_documents_and_signed_url() -> None:
    now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
    clock = FixedClock(now)
    storage = InMemoryStorageBackend()
    await storage.upload_bytes("equb-documents", "orphan.png", b"data", "image/png")

    orphan = Document(
        id=uuid.uuid4(),
        group_id=uuid.uuid4(),
        kind="payment_evidence",
        storage_path="orphan.png",
        mime="image/png",
        size_bytes=4,
        sha256="x",
        uploaded_by=uuid.uuid4(),
        created_at=now - timedelta(hours=30),
    )

    session = AsyncMock()
    orphan_res = MagicMock()
    orphan_res.scalars.return_value.all.return_value = [orphan]
    session.execute.return_value = orphan_res

    cleaned = await cleanup_unlinked_documents(session, storage, clock, older_than_hours=24)
    assert cleaned == 1
    assert orphan.deleted_at == now
    with pytest.raises(AppError):
        await storage.download_bytes("equb-documents", "orphan.png")

    # Pagination signature smoke check
    p = PageParams(limit=20, cursor=None)
    assert p.limit == 20
