"""API router for Payments & Receipts module B07 (D03 B07)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from app.core.audit import AuditService
from app.core.auth import AuthUser, require_role
from app.core.clock import Clock, get_clock
from app.core.database import DbSession
from app.core.errors import AppError, ErrorCode
from app.core.idempotency import IdempotencyDep
from app.core.money import format_money
from app.core.pagination import Page, PageParamsDep
from app.modules.approvals.executors import register_default_executors
from app.modules.approvals.schemas import ApprovalRequestResponse
from app.modules.approvals.service import ApprovalService
from app.modules.documents.service import DocumentService
from app.modules.documents.storage import get_storage_backend
from app.modules.ledger.service import LedgerService
from app.modules.payments.schemas import (
    PaymentLinkDocumentsRequest,
    PaymentRejectRequest,
    PaymentResponse,
    PaymentReverseRequest,
    PaymentSubmitRequest,
    PaymentUpdateRequest,
    ReceiptResponse,
)
from app.modules.payments.service import PaymentService

router = APIRouter(tags=["payments"])


def get_payment_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> PaymentService:
    audit = AuditService(session, request)
    storage = get_storage_backend()
    docs = DocumentService(session, storage, clock, audit)
    ledger = LedgerService(session, clock, audit)
    return PaymentService(session, clock, ledger, docs, audit)


def get_approval_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> ApprovalService:
    register_default_executors()
    audit = AuditService(session, request)
    return ApprovalService(session, clock, audit)


PaymentServiceDep = Annotated[PaymentService, Depends(get_payment_service)]
ApprovalServiceDep = Annotated[ApprovalService, Depends(get_approval_service)]


@router.post(
    "/obligations/{obligation_id}/payments",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_payment(
    obligation_id: uuid.UUID,
    req: PaymentSubmitRequest,
    user: AuthUser,
    idem: IdempotencyDep,
    service: PaymentServiceDep,
) -> PaymentResponse:
    """Submit a member payment (or record on behalf of a member) [idem]."""
    if idem.replay_response is not None:
        return PaymentResponse.model_validate(idem.replay_response)
    res = await service.submit_payment(obligation_id, user, req)
    await idem.save(res.model_dump(mode="json"), status_code=201)
    return res


@router.get("/payments/{payment_id}", response_model=PaymentResponse)
async def get_payment(
    payment_id: uuid.UUID,
    user: AuthUser,
    service: PaymentServiceDep,
) -> PaymentResponse:
    """Get payment details."""
    return await service.get_payment(payment_id, user)


@router.get("/groups/{group_id}/payments", response_model=Page[PaymentResponse])
async def list_group_payments(
    group_id: uuid.UUID,
    user: AuthUser,
    page: PageParamsDep,
    service: PaymentServiceDep,
    status: str | None = None,
    round_id: uuid.UUID | None = None,
    membership_id: uuid.UUID | None = None,
) -> Page[PaymentResponse]:
    """List group payments (members see only their own)."""
    return await service.list_group_payments(
        group_id,
        user,
        page=page,
        status_filter=status,
        round_id=round_id,
        membership_id=membership_id,
    )


@router.patch("/payments/{payment_id}", response_model=PaymentResponse)
async def update_payment(
    payment_id: uuid.UUID,
    req: PaymentUpdateRequest,
    user: AuthUser,
    service: PaymentServiceDep,
) -> PaymentResponse:
    """Edit an unverified submitted payment."""
    return await service.update_payment(payment_id, user, req)


@router.post("/payments/{payment_id}/withdraw", status_code=status.HTTP_204_NO_CONTENT)
async def withdraw_payment(
    payment_id: uuid.UUID,
    user: AuthUser,
    service: PaymentServiceDep,
) -> Response:
    """Withdraw a submitted unverified payment."""
    await service.withdraw_payment(payment_id, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/payments/{payment_id}/documents", response_model=PaymentResponse)
async def attach_payment_documents(
    payment_id: uuid.UUID,
    req: PaymentLinkDocumentsRequest,
    user: AuthUser,
    service: PaymentServiceDep,
) -> PaymentResponse:
    """Attach uploaded evidence documents (max 5) to a payment."""
    return await service.attach_documents(payment_id, user, req)


@router.post("/payments/{payment_id}/verify", response_model=PaymentResponse)
async def verify_payment(
    payment_id: uuid.UUID,
    user: AuthUser,
    idem: IdempotencyDep,
    service: PaymentServiceDep,
) -> PaymentResponse:
    """Verify a submitted payment, allocate principal/penalty, post ledger, issue receipt [idem]."""
    if idem.replay_response is not None:
        return PaymentResponse.model_validate(idem.replay_response)
    res = await service.verify_payment(payment_id, user)
    await idem.save(res.model_dump(mode="json"), status_code=200)
    return res


@router.post("/payments/{payment_id}/reject", response_model=PaymentResponse)
async def reject_payment(
    payment_id: uuid.UUID,
    req: PaymentRejectRequest,
    user: AuthUser,
    idem: IdempotencyDep,
    service: PaymentServiceDep,
) -> PaymentResponse:
    """Reject a submitted payment with a reason [idem]."""
    if idem.replay_response is not None:
        return PaymentResponse.model_validate(idem.replay_response)
    res = await service.reject_payment(payment_id, user, req)
    await idem.save(res.model_dump(mode="json"), status_code=200)
    return res


@router.post(
    "/payments/{payment_id}/reverse",
    response_model=ApprovalRequestResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def reverse_payment(
    payment_id: uuid.UUID,
    req: PaymentReverseRequest,
    user: AuthUser,
    idem: IdempotencyDep,
    service: PaymentServiceDep,
    approvals: ApprovalServiceDep,
    session: DbSession,
) -> ApprovalRequestResponse:
    """Request multi-sig approval to reverse a verified payment [idem]."""
    if idem.replay_response is not None:
        return ApprovalRequestResponse.model_validate(idem.replay_response)
    payment = await service.get_payment(payment_id, user)
    ctx = await require_role(
        payment.group_id, {"owner", "treasurer"}, user, session, active_only=True
    )
    if payment.status != "verified":
        raise AppError(
            ErrorCode.INVALID_STATE_TRANSITION,
            message="Only verified payments can be reversed.",
        )
    approval = await approvals.create_request(
        group_id=payment.group_id,
        action="payment_reverse",
        subject_type="payment",
        subject_id=payment.id,
        payload={
            "payment_id": str(payment.id),
            "obligation_id": str(payment.obligation_id),
            "amount": format_money(payment.amount),
            "reason": req.reason,
        },
        requested_by=user.user_id,
        actor_role=ctx.role,
        reason=req.reason,
    )
    await idem.save(approval.model_dump(mode="json"), status_code=202)
    return approval


@router.get("/payments/{payment_id}/receipt", response_model=ReceiptResponse)
async def get_payment_receipt(
    payment_id: uuid.UUID,
    user: AuthUser,
    service: PaymentServiceDep,
) -> ReceiptResponse:
    """Get official receipt details for a verified payment."""
    return await service.get_payment_receipt(payment_id, user)


@router.get("/receipts/{receipt_id}/pdf")
async def download_receipt_pdf(
    receipt_id: uuid.UUID,
    user: AuthUser,
    service: PaymentServiceDep,
) -> Response:
    """Render and download an official PDF payment receipt."""
    dto, pdf_bytes = await service.get_receipt_pdf(receipt_id, user)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{dto.receipt_no}.pdf"'},
    )
