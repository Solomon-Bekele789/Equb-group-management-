"""Service layer for Payments & Receipts module B07 (D03 B07, D06 §5)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import cast

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import (
    CurrentUser,
    MemberContext,
    check_roles,
    require_active_member,
    require_member,
    require_role,
)
from app.core.clock import Clock, today_in
from app.core.errors import AppError, ErrorCode
from app.core.money import ZERO, allocate_in_order, format_money, quantize_money
from app.core.pagination import Page, PageParams, build_page, decode_cursor
from app.models.document import DocumentLink
from app.models.group import Group
from app.models.ledger import LedgerEntry
from app.models.membership import Membership
from app.models.payment import Payment, Receipt, ReceiptCounter
from app.models.round import Obligation, Round
from app.modules.documents.service import MAX_PAYMENT_DOCUMENTS, DocumentService
from app.modules.ledger.service import LedgerService
from app.modules.payments.pdf import render_receipt_pdf
from app.modules.payments.schemas import (
    PaymentLinkDocumentsRequest,
    PaymentRejectRequest,
    PaymentResponse,
    PaymentStatus,
    PaymentSubmitRequest,
    PaymentUpdateRequest,
    ReceiptResponse,
)

_OFFICER_VERIFY_ROLES = {"owner", "treasurer"}
_OFFICER_RECORD_ROLES = {"owner", "treasurer", "secretary"}
_FULL_READ_ROLES = {"owner", "treasurer", "secretary", "auditor"}


class PaymentService:
    def __init__(
        self,
        session: AsyncSession,
        clock: Clock,
        ledger: LedgerService,
        documents: DocumentService,
        audit: AuditService | None = None,
    ) -> None:
        self.session = session
        self.clock = clock
        self.ledger = ledger
        self.documents = documents
        self.audit = audit

    async def _build_payment_responses(self, payments: list[Payment]) -> list[PaymentResponse]:
        if not payments:
            return []
        payment_ids = [p.id for p in payments]
        membership_ids = list({p.membership_id for p in payments})

        memberships = {
            m.id: m
            for m in (
                await self.session.execute(
                    select(Membership).where(Membership.id.in_(membership_ids))
                )
            )
            .scalars()
            .all()
        }
        receipts = {
            r.payment_id: r
            for r in (
                await self.session.execute(
                    select(Receipt).where(Receipt.payment_id.in_(payment_ids))
                )
            )
            .scalars()
            .all()
        }
        links = (
            await self.session.execute(
                select(DocumentLink.entity_id, DocumentLink.document_id).where(
                    DocumentLink.entity_type == "payment",
                    DocumentLink.entity_id.in_(payment_ids),
                )
            )
        ).all()
        doc_map: dict[uuid.UUID, list[uuid.UUID]] = {}
        for entity_id, doc_id in links:
            doc_map.setdefault(entity_id, []).append(doc_id)

        out: list[PaymentResponse] = []
        for p in payments:
            m = memberships.get(p.membership_id)
            rec = receipts.get(p.id)
            out.append(
                PaymentResponse(
                    id=p.id,
                    group_id=p.group_id,
                    obligation_id=p.obligation_id,
                    membership_id=p.membership_id,
                    member_no=m.member_no if m else 0,
                    member_name=m.display_name if m else "",
                    amount=p.amount,
                    principal_amount=p.principal_amount,
                    penalty_amount=p.penalty_amount,
                    method=p.method,
                    paid_on=p.paid_on,
                    reference=p.reference,
                    status=cast(PaymentStatus, p.status),
                    submitted_by=p.submitted_by,
                    recorded_for_member=p.recorded_for_member,
                    verified_by=p.verified_by,
                    verified_at=p.verified_at,
                    rejected_by=p.rejected_by,
                    rejected_at=p.rejected_at,
                    rejection_reason=p.rejection_reason,
                    reversed_at=p.reversed_at,
                    note=p.note,
                    version=p.version,
                    created_at=p.created_at,
                    receipt_id=rec.id if rec else None,
                    receipt_no=rec.receipt_no if rec else None,
                    document_ids=doc_map.get(p.id, []),
                )
            )
        return out

    async def _check_duplicate_reference(
        self,
        group_id: uuid.UUID,
        method: str,
        reference: str | None,
        *,
        exclude_payment_id: uuid.UUID | None = None,
    ) -> None:
        if method == "cash" and not reference:
            return
        if not reference:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                message="Non-cash payments require a reference of at least 3 characters.",
            )
        if len(reference.strip()) < 3:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                message="Payment reference must be at least 3 characters.",
            )
        stmt = select(Payment.id).where(
            Payment.group_id == group_id,
            Payment.method == method,
            Payment.reference == reference,
            Payment.status.in_(["submitted", "verified"]),
        )
        if exclude_payment_id is not None:
            stmt = stmt.where(Payment.id != exclude_payment_id)
        if (await self.session.execute(stmt)).first() is not None:
            raise AppError(ErrorCode.DUPLICATE_PAYMENT_REFERENCE)

    async def submit_payment(
        self,
        obligation_id: uuid.UUID,
        user: CurrentUser,
        req: PaymentSubmitRequest,
    ) -> PaymentResponse:
        ob = (
            await self.session.execute(select(Obligation).where(Obligation.id == obligation_id))
        ).scalar_one_or_none()
        if ob is None:
            raise AppError(ErrorCode.NOT_FOUND)

        rnd = (
            await self.session.execute(select(Round).where(Round.id == ob.round_id))
        ).scalar_one()
        if rnd.status == "closed":
            raise AppError(ErrorCode.ROUND_CLOSED)
        if rnd.status != "open":
            raise AppError(ErrorCode.ROUND_NOT_OPEN)

        if ob.status == "cancelled":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION, message="Obligation is cancelled.")
        if ob.status == "paid":
            raise AppError(ErrorCode.OVERPAYMENT, message="Obligation is already paid in full.")

        ctx: MemberContext = await require_active_member(ob.group_id, user, self.session)
        is_own = ctx.membership_id == ob.membership_id
        recorded_for_member = req.recorded_for_member or not is_own
        if not is_own or req.recorded_for_member:
            check_roles(ctx, _OFFICER_RECORD_ROLES)

        total_due = quantize_money(ob.base_amount + ob.penalty_amount)
        remaining_due = quantize_money(total_due - ob.verified_amount)
        if req.amount > remaining_due:
            raise AppError(
                ErrorCode.OVERPAYMENT,
                message=(
                    f"Payment amount {format_money(req.amount)} exceeds remaining due "
                    f"{format_money(remaining_due)}."
                ),
            )

        rules = rnd.rules_snapshot or {}
        allow_partial = bool(rules.get("allow_partial_payments", True))
        if not allow_partial and req.amount < remaining_due:
            raise AppError(
                ErrorCode.RULE_VIOLATION,
                message="Partial payments are not allowed in this round.",
            )

        await self._check_duplicate_reference(ob.group_id, req.method, req.reference)

        now = self.clock.now()
        payment = Payment(
            id=uuid.uuid4(),
            group_id=ob.group_id,
            obligation_id=ob.id,
            membership_id=ob.membership_id,
            amount=quantize_money(req.amount),
            principal_amount=ZERO,
            penalty_amount=ZERO,
            method=req.method,
            paid_on=req.paid_on,
            reference=req.reference,
            status="submitted",
            submitted_by=user.user_id,
            recorded_for_member=recorded_for_member,
            note=req.note,
            version=1,
            created_at=now,
        )
        self.session.add(payment)
        await self.session.flush()

        if req.document_ids:
            await self.documents.link_documents(
                req.document_ids,
                group_id=ob.group_id,
                entity_type="payment",
                entity_id=payment.id,
                max_links=MAX_PAYMENT_DOCUMENTS,
            )

        if self.audit:
            await self.audit.log(
                action="payment.submitted",
                entity_type="payment",
                entity_id=payment.id,
                group_id=ob.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                after={
                    "obligation_id": str(ob.id),
                    "amount": format_money(payment.amount),
                    "method": payment.method,
                    "recorded_for_member": recorded_for_member,
                },
            )

        return (await self._build_payment_responses([payment]))[0]

    async def list_group_payments(
        self,
        group_id: uuid.UUID,
        user: CurrentUser,
        *,
        page: PageParams,
        status_filter: str | None = None,
        round_id: uuid.UUID | None = None,
        membership_id: uuid.UUID | None = None,
    ) -> Page[PaymentResponse]:
        ctx = await require_member(group_id, user, self.session)
        stmt = select(Payment).where(Payment.group_id == group_id)

        if ctx.role not in _FULL_READ_ROLES:
            stmt = stmt.where(Payment.membership_id == ctx.membership_id)
        elif membership_id is not None:
            stmt = stmt.where(Payment.membership_id == membership_id)

        if status_filter is not None:
            stmt = stmt.where(Payment.status == status_filter)
        if round_id is not None:
            stmt = stmt.join(Obligation, Obligation.id == Payment.obligation_id).where(
                Obligation.round_id == round_id
            )

        if page.cursor:
            c_created_str, c_id_str = decode_cursor(page.cursor, expected_length=2)
            c_created = datetime.fromisoformat(str(c_created_str))
            c_id = uuid.UUID(str(c_id_str))
            stmt = stmt.where(
                or_(
                    Payment.created_at < c_created,
                    and_(Payment.created_at == c_created, Payment.id < c_id),
                )
            )

        stmt = stmt.order_by(Payment.created_at.desc(), Payment.id.desc()).limit(page.limit + 1)
        rows = list((await self.session.execute(stmt)).scalars().all())
        items = await self._build_payment_responses(rows)
        return build_page(items, page.limit, lambda p: (p.created_at.isoformat(), str(p.id)))

    async def _load_authorized_payment(
        self, payment_id: uuid.UUID, user: CurrentUser
    ) -> tuple[Payment, MemberContext]:
        payment = (
            await self.session.execute(select(Payment).where(Payment.id == payment_id))
        ).scalar_one_or_none()
        if payment is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_member(payment.group_id, user, self.session)
        if ctx.role not in _FULL_READ_ROLES and payment.membership_id != ctx.membership_id:
            raise AppError(ErrorCode.AUTH_FORBIDDEN)
        return payment, ctx

    async def get_payment(self, payment_id: uuid.UUID, user: CurrentUser) -> PaymentResponse:
        payment, _ = await self._load_authorized_payment(payment_id, user)
        return (await self._build_payment_responses([payment]))[0]

    async def update_payment(
        self, payment_id: uuid.UUID, user: CurrentUser, req: PaymentUpdateRequest
    ) -> PaymentResponse:
        payment, ctx = await self._load_authorized_payment(payment_id, user)
        if payment.submitted_by != user.user_id and ctx.role not in _OFFICER_VERIFY_ROLES:
            raise AppError(ErrorCode.AUTH_FORBIDDEN)
        if payment.status == "verified":
            raise AppError(ErrorCode.PAYMENT_ALREADY_VERIFIED)
        if payment.status != "submitted":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        ob = (
            await self.session.execute(
                select(Obligation).where(Obligation.id == payment.obligation_id)
            )
        ).scalar_one()
        new_amount = quantize_money(req.amount) if req.amount is not None else payment.amount
        remaining = quantize_money(ob.base_amount + ob.penalty_amount - ob.verified_amount)
        if new_amount > remaining:
            raise AppError(ErrorCode.OVERPAYMENT)

        new_method = req.method or payment.method
        new_ref = req.reference.strip() or None if req.reference is not None else payment.reference
        await self._check_duplicate_reference(
            payment.group_id,
            new_method,
            new_ref,
            exclude_payment_id=payment.id,
        )

        before = {
            "amount": format_money(payment.amount),
            "method": payment.method,
            "reference": payment.reference,
        }
        payment.amount = new_amount
        payment.method = new_method
        payment.reference = new_ref
        if req.paid_on is not None:
            payment.paid_on = req.paid_on
        if req.note is not None:
            payment.note = req.note
        payment.version += 1
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="payment.updated",
                entity_type="payment",
                entity_id=payment.id,
                group_id=payment.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                before=before,
                after={
                    "amount": format_money(payment.amount),
                    "method": payment.method,
                    "reference": payment.reference,
                },
            )
        return (await self._build_payment_responses([payment]))[0]

    async def withdraw_payment(self, payment_id: uuid.UUID, user: CurrentUser) -> None:
        payment, ctx = await self._load_authorized_payment(payment_id, user)
        if payment.submitted_by != user.user_id and ctx.role not in _OFFICER_VERIFY_ROLES:
            raise AppError(ErrorCode.AUTH_FORBIDDEN)
        if payment.status == "verified":
            raise AppError(ErrorCode.PAYMENT_ALREADY_VERIFIED)
        if payment.status != "submitted":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        if self.audit:
            await self.audit.log(
                action="payment.withdrawn",
                entity_type="payment",
                entity_id=payment.id,
                group_id=payment.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                before={
                    "obligation_id": str(payment.obligation_id),
                    "amount": format_money(payment.amount),
                },
            )
        await self.session.execute(
            delete(DocumentLink).where(
                DocumentLink.entity_type == "payment",
                DocumentLink.entity_id == payment.id,
            )
        )
        await self.session.delete(payment)
        await self.session.flush()

    async def attach_documents(
        self,
        payment_id: uuid.UUID,
        user: CurrentUser,
        req: PaymentLinkDocumentsRequest,
    ) -> PaymentResponse:
        payment, ctx = await self._load_authorized_payment(payment_id, user)
        if payment.submitted_by != user.user_id and ctx.role not in _OFFICER_VERIFY_ROLES:
            raise AppError(ErrorCode.AUTH_FORBIDDEN)
        if payment.status in ("rejected", "reversed"):
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        await self.documents.link_documents(
            req.document_ids,
            group_id=payment.group_id,
            entity_type="payment",
            entity_id=payment.id,
            max_links=MAX_PAYMENT_DOCUMENTS,
        )
        return (await self._build_payment_responses([payment]))[0]

    async def _next_receipt_no(self, group_id: uuid.UUID, group_no: str) -> str:
        stmt = (
            pg_insert(ReceiptCounter)
            .values(group_id=group_id, last_no=0)
            .on_conflict_do_nothing(index_elements=[ReceiptCounter.group_id])
        )
        await self.session.execute(stmt)
        counter = (
            await self.session.execute(
                select(ReceiptCounter).where(ReceiptCounter.group_id == group_id).with_for_update()
            )
        ).scalar_one()
        counter.last_no += 1
        await self.session.flush()
        return f"RCP-{group_no}-{counter.last_no:06d}"

    async def verify_payment(self, payment_id: uuid.UUID, user: CurrentUser) -> PaymentResponse:
        # Read target obligation first, then lock in canonical order: Obligation -> Payment.
        stub = (
            await self.session.execute(select(Payment).where(Payment.id == payment_id))
        ).scalar_one_or_none()
        if stub is None:
            raise AppError(ErrorCode.NOT_FOUND)

        ctx = await require_role(
            stub.group_id, _OFFICER_VERIFY_ROLES, user, self.session, active_only=True
        )

        ob = (
            await self.session.execute(
                select(Obligation).where(Obligation.id == stub.obligation_id).with_for_update()
            )
        ).scalar_one()
        payment = (
            await self.session.execute(
                select(Payment).where(Payment.id == payment_id).with_for_update()
            )
        ).scalar_one()

        if payment.submitted_by == user.user_id:
            raise AppError(ErrorCode.SELF_APPROVAL_NOT_ALLOWED)
        if payment.status == "verified":
            raise AppError(ErrorCode.PAYMENT_ALREADY_VERIFIED)
        if payment.status != "submitted":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        rnd = (
            await self.session.execute(select(Round).where(Round.id == ob.round_id))
        ).scalar_one()
        if rnd.status == "closed":
            raise AppError(ErrorCode.ROUND_CLOSED)

        # Sum principal and penalty already allocated on this obligation from verified payments
        alloc_row = (
            await self.session.execute(
                select(
                    func.coalesce(func.sum(Payment.principal_amount), ZERO),
                    func.coalesce(func.sum(Payment.penalty_amount), ZERO),
                ).where(
                    Payment.obligation_id == ob.id,
                    Payment.status == "verified",
                )
            )
        ).one()
        paid_principal = quantize_money(Decimal(str(alloc_row[0])))
        paid_penalty = quantize_money(Decimal(str(alloc_row[1])))

        rem_principal = max(ZERO, quantize_money(ob.base_amount - paid_principal))
        rem_penalty = max(ZERO, quantize_money(ob.penalty_amount - paid_penalty))

        try:
            principal_alloc, penalty_alloc = allocate_in_order(
                payment.amount, [rem_principal, rem_penalty]
            )
        except ValueError as exc:
            raise AppError(
                ErrorCode.OVERPAYMENT,
                message=(
                    f"Payment amount {format_money(payment.amount)} exceeds remaining due "
                    f"{format_money(rem_principal + rem_penalty)}."
                ),
            ) from exc

        now = self.clock.now()
        payment.principal_amount = principal_alloc
        payment.penalty_amount = penalty_alloc
        payment.status = "verified"
        payment.verified_by = user.user_id
        payment.verified_at = now
        payment.version += 1

        ob.verified_amount = quantize_money(ob.verified_amount + payment.amount)
        ob.version += 1
        if ob.verified_amount >= quantize_money(ob.base_amount + ob.penalty_amount):
            ob.status = "paid"
            ob.paid_at = now

        if principal_alloc > ZERO:
            await self.ledger.post(
                group_id=payment.group_id,
                entry_type="contribution",
                direction="in",
                amount=principal_alloc,
                method=payment.method,
                occurred_on=payment.paid_on,
                created_by=user.user_id,
                actor_role=ctx.role,
                round_id=ob.round_id,
                membership_id=payment.membership_id,
                payment_id=payment.id,
                reference=payment.reference,
                memo=payment.note,
            )
        if penalty_alloc > ZERO:
            await self.ledger.post(
                group_id=payment.group_id,
                entry_type="penalty",
                direction="in",
                amount=penalty_alloc,
                method=payment.method,
                occurred_on=payment.paid_on,
                created_by=user.user_id,
                actor_role=ctx.role,
                round_id=ob.round_id,
                membership_id=payment.membership_id,
                payment_id=payment.id,
                reference=payment.reference,
                memo=payment.note,
            )

        group = (
            await self.session.execute(select(Group).where(Group.id == payment.group_id))
        ).scalar_one()
        receipt_no = await self._next_receipt_no(group.id, group.group_no)
        receipt = Receipt(
            id=uuid.uuid4(),
            group_id=group.id,
            payment_id=payment.id,
            receipt_no=receipt_no,
            issued_at=now,
            issued_by=user.user_id,
        )
        self.session.add(receipt)
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="payment.verified",
                entity_type="payment",
                entity_id=payment.id,
                group_id=payment.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                after={
                    "principal_amount": format_money(principal_alloc),
                    "penalty_amount": format_money(penalty_alloc),
                    "receipt_no": receipt_no,
                    "obligation_status": ob.status,
                },
            )
        return (await self._build_payment_responses([payment]))[0]

    async def reject_payment(
        self, payment_id: uuid.UUID, user: CurrentUser, req: PaymentRejectRequest
    ) -> PaymentResponse:
        payment = (
            await self.session.execute(
                select(Payment).where(Payment.id == payment_id).with_for_update()
            )
        ).scalar_one_or_none()
        if payment is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_role(
            payment.group_id, _OFFICER_VERIFY_ROLES, user, self.session, active_only=True
        )
        if payment.status == "verified":
            raise AppError(ErrorCode.PAYMENT_ALREADY_VERIFIED)
        if payment.status != "submitted":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        now = self.clock.now()
        payment.status = "rejected"
        payment.rejected_by = user.user_id
        payment.rejected_at = now
        payment.rejection_reason = req.reason
        payment.version += 1
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="payment.rejected",
                entity_type="payment",
                entity_id=payment.id,
                group_id=payment.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                after={"reason": req.reason},
            )
        return (await self._build_payment_responses([payment]))[0]

    async def execute_payment_reversal(
        self,
        *,
        payment_id: uuid.UUID,
        executed_by: uuid.UUID,
        reason: str,
    ) -> dict[str, str]:
        """Approved execution hook: reverse ledger entries and restore obligation balance."""
        stub = (
            await self.session.execute(select(Payment).where(Payment.id == payment_id))
        ).scalar_one_or_none()
        if stub is None:
            raise AppError(ErrorCode.NOT_FOUND)

        ob = (
            await self.session.execute(
                select(Obligation).where(Obligation.id == stub.obligation_id).with_for_update()
            )
        ).scalar_one()
        payment = (
            await self.session.execute(
                select(Payment).where(Payment.id == payment_id).with_for_update()
            )
        ).scalar_one()
        if payment.status != "verified":
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                message="Only verified payments can be reversed.",
            )

        group = (
            await self.session.execute(select(Group).where(Group.id == payment.group_id))
        ).scalar_one()
        occurred = today_in(self.clock, group.timezone)

        entries = list(
            (
                await self.session.execute(
                    select(LedgerEntry)
                    .where(
                        LedgerEntry.payment_id == payment.id,
                        LedgerEntry.direction == "in",
                    )
                    .order_by(LedgerEntry.entry_no.asc())
                )
            )
            .scalars()
            .all()
        )
        reversal_ids: list[str] = []
        for entry in entries:
            rev = await self.ledger.post(
                group_id=payment.group_id,
                entry_type="reversal",
                direction="out",
                amount=entry.amount,
                method=entry.method,
                occurred_on=occurred,
                created_by=executed_by,
                actor_role="approval_executor",
                round_id=entry.round_id,
                membership_id=entry.membership_id,
                payment_id=payment.id,
                reverses_entry_id=entry.id,
                reference=payment.reference,
                memo=f"Reversal: {reason}",
            )
            reversal_ids.append(str(rev.id))

        now = self.clock.now()
        payment.status = "reversed"
        payment.reversed_at = now
        payment.version += 1

        ob.verified_amount = max(ZERO, quantize_money(ob.verified_amount - payment.amount))
        if ob.verified_amount < quantize_money(ob.base_amount + ob.penalty_amount):
            ob.status = "open"
            ob.paid_at = None
        ob.version += 1
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="payment.reversed",
                entity_type="payment",
                entity_id=payment.id,
                group_id=payment.group_id,
                actor_user_id=executed_by,
                after={"reason": reason, "reversal_entry_ids": reversal_ids},
            )
        return {"payment_id": str(payment.id), "status": "reversed"}

    async def get_payment_receipt(
        self, payment_id: uuid.UUID, user: CurrentUser
    ) -> ReceiptResponse:
        payment, _ = await self._load_authorized_payment(payment_id, user)
        receipt = (
            await self.session.execute(select(Receipt).where(Receipt.payment_id == payment.id))
        ).scalar_one_or_none()
        if receipt is None:
            raise AppError(ErrorCode.NOT_FOUND, message="Receipt not found for this payment.")
        return await self._build_receipt_response(receipt, payment)

    async def _build_receipt_response(self, receipt: Receipt, payment: Payment) -> ReceiptResponse:
        group = (
            await self.session.execute(select(Group).where(Group.id == receipt.group_id))
        ).scalar_one()
        membership = (
            await self.session.execute(
                select(Membership).where(Membership.id == payment.membership_id)
            )
        ).scalar_one()
        ob = (
            await self.session.execute(
                select(Obligation).where(Obligation.id == payment.obligation_id)
            )
        ).scalar_one()
        rnd = (
            await self.session.execute(select(Round).where(Round.id == ob.round_id))
        ).scalar_one()
        return ReceiptResponse(
            id=receipt.id,
            group_id=receipt.group_id,
            payment_id=receipt.payment_id,
            receipt_no=receipt.receipt_no,
            issued_at=receipt.issued_at,
            issued_by=receipt.issued_by,
            amount=payment.amount,
            principal_amount=payment.principal_amount,
            penalty_amount=payment.penalty_amount,
            method=payment.method,
            paid_on=payment.paid_on,
            reference=payment.reference,
            member_no=membership.member_no,
            member_name=membership.display_name,
            round_no=rnd.round_no,
            group_name=group.name,
            currency=group.currency,
        )

    async def get_receipt_pdf(
        self, receipt_id: uuid.UUID, user: CurrentUser
    ) -> tuple[ReceiptResponse, bytes]:
        receipt = (
            await self.session.execute(select(Receipt).where(Receipt.id == receipt_id))
        ).scalar_one_or_none()
        if receipt is None:
            raise AppError(ErrorCode.NOT_FOUND)
        payment, _ = await self._load_authorized_payment(receipt.payment_id, user)
        dto = await self._build_receipt_response(receipt, payment)
        return dto, render_receipt_pdf(dto)
