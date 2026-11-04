"""Tests for Documents module B15 (D03 B15, D08 §2.2, §6)."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.core.auth import CurrentUser, MemberContext
from app.core.errors import AppError, ErrorCode
from app.models.document import Document
from app.modules.documents.service import (
    MAX_SIZE_BYTES,
    DocumentService,
    LocalStorageBackend,
    _check_file,
)


def test_check_file_valid_types() -> None:
    # JPEG
    _check_file(b"\xff\xd8\xff\xe0\x00\x10JFIF", "image/jpeg")
    # PNG
    _check_file(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR", "image/png")
    # PDF
    _check_file(b"%PDF-1.4 header contents", "application/pdf")
    # WebP (RIFF....WEBP)
    webp_data = b"RIFF\x00\x00\x00\x00WEBPVP8 "
    _check_file(webp_data, "image/webp")


def test_check_file_type_spoofing_rejected() -> None:
    # Declared as image/jpeg but content is text/html or wrong magic
    with pytest.raises(AppError) as exc:
        _check_file(b"<html><body>Not an image</body></html>", "image/jpeg")
    assert exc.value.code == ErrorCode.FILE_TYPE_NOT_ALLOWED


def test_check_file_disallowed_mime() -> None:
    with pytest.raises(AppError) as exc:
        _check_file(b"MZ\x90\x00", "application/x-dosexec")
    assert exc.value.code == ErrorCode.FILE_TYPE_NOT_ALLOWED


@pytest.mark.asyncio
async def test_upload_document_file_too_large() -> None:
    group_id = uuid.uuid4()
    user_id = uuid.uuid4()
    mock_session = AsyncMock()
    storage = LocalStorageBackend()
    service = DocumentService(mock_session, storage)

    user = CurrentUser(user_id=user_id, phone="+251911000000")
    ctx = MemberContext(
        user=user,
        group_id=group_id,
        membership_id=uuid.uuid4(),
        role="member",
        status="active",
        member_no=1,
        payout_position=None,
    )

    oversize_data = b"%PDF" + (b"0" * (MAX_SIZE_BYTES + 10))
    with pytest.raises(AppError) as exc:
        await service.upload_document(
            group_id=group_id,
            kind="payment_evidence",
            data=oversize_data,
            mime="application/pdf",
            original_name="bank_slip.pdf",
            user=user,
            ctx=ctx,
        )
    assert exc.value.code == ErrorCode.FILE_TOO_LARGE


@pytest.mark.asyncio
async def test_upload_document_success() -> None:
    group_id = uuid.uuid4()
    user_id = uuid.uuid4()
    mock_session = AsyncMock()
    storage = LocalStorageBackend()
    service = DocumentService(mock_session, storage)

    user = CurrentUser(user_id=user_id, phone="+251911000000")
    ctx = MemberContext(
        user=user,
        group_id=group_id,
        membership_id=uuid.uuid4(),
        role="member",
        status="active",
        member_no=1,
        payout_position=None,
    )

    valid_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRdata"
    doc_resp = await service.upload_document(
        group_id=group_id,
        kind="payment_evidence",
        data=valid_png,
        mime="image/png",
        original_name="receipt.png",
        user=user,
        ctx=ctx,
    )

    assert doc_resp.kind == "payment_evidence"
    assert doc_resp.mime == "image/png"
    assert doc_resp.original_name == "receipt.png"
    assert doc_resp.size_bytes == len(valid_png)
    assert doc_resp.uploaded_by == user_id


@pytest.mark.asyncio
async def test_get_signed_url_success() -> None:
    group_id = uuid.uuid4()
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    mock_session = AsyncMock()
    storage = LocalStorageBackend()
    service = DocumentService(mock_session, storage)

    user = CurrentUser(user_id=user_id, phone="+251911000000")
    ctx = MemberContext(
        user=user,
        group_id=group_id,
        membership_id=uuid.uuid4(),
        role="member",
        status="active",
        member_no=1,
        payout_position=None,
    )

    doc = Document(
        id=doc_id,
        group_id=group_id,
        kind="payment_evidence",
        storage_path="groups/test.png",
        original_name="test.png",
        mime="image/png",
        size_bytes=100,
        sha256="abc",
        uploaded_by=user_id,
    )
    doc_res = MagicMock()
    doc_res.scalar_one_or_none.return_value = doc
    mock_session.execute.return_value = doc_res

    url_resp = await service.get_signed_url(doc_id, user, ctx)
    assert url_resp.url != ""
    assert url_resp.expires_in_seconds == 60


@pytest.mark.asyncio
async def test_delete_document_locked_fails() -> None:
    group_id = uuid.uuid4()
    user_id = uuid.uuid4()
    doc_id = uuid.uuid4()
    mock_session = AsyncMock()
    storage = LocalStorageBackend()
    service = DocumentService(mock_session, storage)

    user = CurrentUser(user_id=user_id, phone="+251911000000")
    ctx = MemberContext(
        user=user,
        group_id=group_id,
        membership_id=uuid.uuid4(),
        role="owner",
        status="active",
        member_no=1,
        payout_position=None,
    )

    doc = Document(
        id=doc_id,
        group_id=group_id,
        kind="payment_evidence",
        storage_path="groups/locked.png",
        original_name="locked.png",
        mime="image/png",
        size_bytes=100,
        sha256="abc",
        uploaded_by=user_id,
    )
    doc_res = MagicMock()
    doc_res.scalar_one_or_none.return_value = doc

    # Count of locked links > 0
    locked_count_res = MagicMock()
    locked_count_res.scalar_one.return_value = 1

    mock_session.execute.side_effect = [doc_res, locked_count_res]

    with pytest.raises(AppError) as exc:
        await service.delete_document(doc_id, user, ctx)
    assert exc.value.code == ErrorCode.DOCUMENT_LOCKED
