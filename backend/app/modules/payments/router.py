"""API router for Payments & Receipts module B07 (D03 B07)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy import select

from app.core.audit import AuditService
from app.core.auth import AuthUser, require_member
from app.core.database import DbSession
from app.core.errors import AppError, ErrorCode
from app.models.payment import Payment, Receipt
from app.models.round import Obligation
from app.modules.payments.schemas import (
    LinkDocumentsRequest,
    PaymentListResponse,
    PaymentRejectRequest,
    PaymentResponse,
    PaymentSubmitRequest,
    PaymentUpdateRequest,
    PaymentVerifyResponse,
    ReceiptResponse,
)
from app.modules.payments.service import PaymentService

router = APIRouter(tags=["payments"])


def _get_service(session: DbSession, request: Request) -> PaymentService:
    return PaymentService(session, AuditService(session, request))


# ──────────────────────────────────────────────────────────────────
# POST /obligations/{id}/payments  [idem]
# ──────────────────────────────────────────────────────────────────


@router.post(
    "/obligations/{id}/payments",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_payment(
    id: uuid.UUID,
    req: PaymentSubmitRequest,
    user: AuthUser,
    session: DbSession,
    service: Annotated[PaymentService, Depends(_get_service)],
    for_membership_id: Annotated[uuid.UUID | None, Query()] = None,
) -> PaymentResponse:
    """Submit a payment confirmation against an obligation (or officer records for a member)."""
    res = await session.execute(select(Obligation).where(Obligation.id == id))
    ob = res.scalar_one_or_none()
    if ob is None:
        raise AppError(ErrorCode.NOT_FOUND, message="Obligation not found.")

    ctx = await require_member(ob.group_id, user, session)
    return await service.submit_payment(
        obligation_id=id,
        req=req,
        user=user,
        ctx=ctx,
        for_membership_id=for_membership_id,
    )


# ──────────────────────────────────────────────────────────────────
# GET /payments/{id}
# ──────────────────────────────────────────────────────────────────


@router.get("/payments/{id}", response_model=PaymentResponse)
async def get_payment(
    id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    service: Annotated[PaymentService, Depends(_get_service)],
) -> PaymentResponse:
    """Get payment details by ID."""
    res = await session.execute(select(Payment).where(Payment.id == id))
    p = res.scalar_one_or_none()
    if p is None:
        raise AppError(ErrorCode.NOT_FOUND, message="Payment not found.")

    ctx = await require_member(p.group_id, user, session)
    return await service.get_payment(id, ctx)


# ──────────────────────────────────────────────────────────────────
# GET /groups/{id}/payments
# ──────────────────────────────────────────────────────────────────


@router.get("/groups/{id}/payments", response_model=PaymentListResponse)
async def list_payments(
    id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    service: Annotated[PaymentService, Depends(_get_service)],
    status: Annotated[str | None, Query()] = None,
    round_id: Annotated[uuid.UUID | None, Query()] = None,
    member_id: Annotated[uuid.UUID | None, Query()] = None,
    method: Annotated[str | None, Query()] = None,
    from_date: Annotated[date | None, Query(alias="from")] = None,
    to_date: Annotated[date | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[uuid.UUID | None, Query()] = None,
) -> PaymentListResponse:
    """List payments for a group."""
    await require_member(id, user, session)
    payments = await service.list_payments(
        id,
        status=status,
        round_id=round_id,
        member_id=member_id,
        method=method,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        cursor=cursor,
    )
    next_cursor = payments[-1].id if len(payments) == limit else None
    return PaymentListResponse(items=payments, next_cursor=next_cursor)


# ──────────────────────────────────────────────────────────────────
# PATCH /payments/{id}
# ──────────────────────────────────────────────────────────────────


@router.patch("/payments/{id}", response_model=PaymentResponse)
async def update_payment(
    id: uuid.UUID,
    req: PaymentUpdateRequest,
    user: AuthUser,
    session: DbSession,
    service: Annotated[PaymentService, Depends(_get_service)],
) -> PaymentResponse:
    """Update a submitted payment before it is verified."""
    res = await session.execute(select(Payment).where(Payment.id == id))
    p = res.scalar_one_or_none()
    if p is None:
        raise AppError(ErrorCode.NOT_FOUND, message="Payment not found.")

    ctx = await require_member(p.group_id, user, session)
    return await service.update_payment(id, req, user, ctx)


# ──────────────────────────────────────────────────────────────────
# POST /payments/{id}/withdraw
# ──────────────────────────────────────────────────────────────────


@router.post("/payments/{id}/withdraw", response_model=PaymentResponse)
async def withdraw_payment(
    id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    service: Annotated[PaymentService, Depends(_get_service)],
) -> PaymentResponse:
    """Withdraw a submitted payment."""
    res = await session.execute(select(Payment).where(Payment.id == id))
    p = res.scalar_one_or_none()
    if p is None:
        raise AppError(ErrorCode.NOT_FOUND, message="Payment not found.")

    ctx = await require_member(p.group_id, user, session)
    return await service.withdraw_payment(id, user, ctx)


# ──────────────────────────────────────────────────────────────────
# POST /payments/{id}/documents
# ──────────────────────────────────────────────────────────────────


@router.post("/payments/{id}/documents", status_code=status.HTTP_204_NO_CONTENT)
async def link_payment_documents(
    id: uuid.UUID,
    req: LinkDocumentsRequest,
    user: AuthUser,
    session: DbSession,
    service: Annotated[PaymentService, Depends(_get_service)],
) -> None:
    """Link up to 5 uploaded evidence documents to a payment."""
    res = await session.execute(select(Payment).where(Payment.id == id))
    p = res.scalar_one_or_none()
    if p is None:
        raise AppError(ErrorCode.NOT_FOUND, message="Payment not found.")

    ctx = await require_member(p.group_id, user, session)
    await service.link_documents(id, req.document_ids, user, ctx)


# ──────────────────────────────────────────────────────────────────
# POST /payments/{id}/verify  [idem]
# ──────────────────────────────────────────────────────────────────


@router.post("/payments/{id}/verify", response_model=PaymentVerifyResponse)
async def verify_payment(
    id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    service: Annotated[PaymentService, Depends(_get_service)],
) -> PaymentVerifyResponse:
    """Verify a payment with row-lock and allocate receipt."""
    res = await session.execute(select(Payment).where(Payment.id == id))
    p = res.scalar_one_or_none()
    if p is None:
        raise AppError(ErrorCode.NOT_FOUND, message="Payment not found.")

    ctx = await require_member(p.group_id, user, session)
    payment, receipt = await service.verify_payment(id, user, ctx)
    return PaymentVerifyResponse(payment=payment, receipt=receipt)


# ──────────────────────────────────────────────────────────────────
# POST /payments/{id}/reject  [idem]
# ──────────────────────────────────────────────────────────────────


@router.post("/payments/{id}/reject", response_model=PaymentResponse)
async def reject_payment(
    id: uuid.UUID,
    req: PaymentRejectRequest,
    user: AuthUser,
    session: DbSession,
    service: Annotated[PaymentService, Depends(_get_service)],
) -> PaymentResponse:
    """Reject a submitted payment with a mandatory reason."""
    res = await session.execute(select(Payment).where(Payment.id == id))
    p = res.scalar_one_or_none()
    if p is None:
        raise AppError(ErrorCode.NOT_FOUND, message="Payment not found.")

    ctx = await require_member(p.group_id, user, session)
    return await service.reject_payment(id, req, user, ctx)


# ──────────────────────────────────────────────────────────────────
# POST /payments/{id}/reverse  [idem]
# ──────────────────────────────────────────────────────────────────


@router.post("/payments/{id}/reverse", response_model=PaymentResponse)
async def reverse_payment(
    id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    service: Annotated[PaymentService, Depends(_get_service)],
) -> PaymentResponse:
    """Reverse a verified payment (Phase 4 stub: marks reversed and restores balance)."""
    res = await session.execute(select(Payment).where(Payment.id == id))
    p = res.scalar_one_or_none()
    if p is None:
        raise AppError(ErrorCode.NOT_FOUND, message="Payment not found.")

    ctx = await require_member(p.group_id, user, session)
    return await service.reverse_payment(id, user, ctx)


# ──────────────────────────────────────────────────────────────────
# GET /payments/{id}/receipt
# ──────────────────────────────────────────────────────────────────


@router.get("/payments/{id}/receipt", response_model=ReceiptResponse)
async def get_payment_receipt(
    id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
    service: Annotated[PaymentService, Depends(_get_service)],
) -> ReceiptResponse:
    """Get the issued receipt for a verified payment."""
    res = await session.execute(select(Payment).where(Payment.id == id))
    p = res.scalar_one_or_none()
    if p is None:
        raise AppError(ErrorCode.NOT_FOUND, message="Payment not found.")

    ctx = await require_member(p.group_id, user, session)
    return await service.get_receipt(id, ctx)


# ──────────────────────────────────────────────────────────────────
# GET /receipts/{id}/pdf
# ──────────────────────────────────────────────────────────────────


@router.get("/receipts/{id}/pdf")
async def get_receipt_pdf(
    id: uuid.UUID,
    user: AuthUser,
    session: DbSession,
) -> Response:
    """Download receipt as PDF."""
    res = await session.execute(select(Receipt).where(Receipt.id == id))
    receipt = res.scalar_one_or_none()
    if receipt is None:
        raise AppError(ErrorCode.NOT_FOUND, message="Receipt not found.")

    await require_member(receipt.group_id, user, session)

    pdf_stub = (
        b"%PDF-1.4\n"
        b"1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Count 1/Kids[3 0 R]>>endobj\n"
        b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R/Resources<<>>>>endobj\n"
        b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n"
        b"0000000052 00000 n \n0000000108 00000 n \n"
        b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n185\n%%EOF\n"
    )
    return Response(
        content=pdf_stub,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="receipt-{receipt.receipt_no}.pdf"'},
    )
