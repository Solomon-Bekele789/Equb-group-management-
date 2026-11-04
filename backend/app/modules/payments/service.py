"""PaymentService: B07 — submit, verify, reject, withdraw, reverse payments (D03 B07).

Key rules:
- Verification locks the obligation row (SELECT FOR UPDATE).
- Principal/penalty split: principal = min(amount, base_remaining); rest goes to penalty.
- No overpayment: verified_amount + new amount <= base_amount + penalty_amount.
- Verifier ≠ submitter AND verifier ≠ payer's user (SELF_APPROVAL_NOT_ALLOWED).
- Receipt number is gapless per group (receipt_counters row-lock).
- LedgerService.post() is called for contribution and penalty entries.
- Reversal is a stub that sets status='reversed' (full approval in B11).
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import AuditService
from app.core.auth import CurrentUser, MemberContext, check_roles
from app.core.errors import AppError, ErrorCode
from app.models.group import Group, GroupSettings
from app.models.membership import Membership
from app.models.payment import Payment, Receipt, ReceiptCounter
from app.models.round import Obligation
from app.modules.ledger.service import LedgerService, PostLedgerParams
from app.modules.payments.schemas import (
    PaymentRejectRequest,
    PaymentResponse,
    PaymentSubmitRequest,
    PaymentUpdateRequest,
    ReceiptResponse,
)


class PaymentService:
    def __init__(self, session: AsyncSession, audit: AuditService | None = None) -> None:
        self.session = session
        self.audit = audit

    # ──────────────────────────────────────────────────────────────────
    # Helpers
    # ──────────────────────────────────────────────────────────────────

    async def _get_obligation(self, obligation_id: uuid.UUID) -> Obligation:
        res = await self.session.execute(
            select(Obligation)
            .where(Obligation.id == obligation_id)
            .options(selectinload(Obligation.round))
        )
        ob = res.scalar_one_or_none()
        if ob is None:
            raise AppError(ErrorCode.NOT_FOUND, message="Obligation not found.")
        return ob

    async def _get_obligation_locked(self, obligation_id: uuid.UUID) -> Obligation:
        """SELECT FOR UPDATE to prevent concurrent verification races."""
        res = await self.session.execute(
            select(Obligation)
            .where(Obligation.id == obligation_id)
            .with_for_update()
            .options(selectinload(Obligation.round))
        )
        ob = res.scalar_one_or_none()
        if ob is None:
            raise AppError(ErrorCode.NOT_FOUND, message="Obligation not found.")
        return ob

    async def _get_payment(self, payment_id: uuid.UUID) -> Payment:
        res = await self.session.execute(
            select(Payment)
            .where(Payment.id == payment_id)
            .options(selectinload(Payment.obligation).selectinload(Obligation.round))
        )
        p = res.scalar_one_or_none()
        if p is None:
            raise AppError(ErrorCode.NOT_FOUND, message="Payment not found.")
        return p

    async def _get_group(self, group_id: uuid.UUID) -> Group:
        res = await self.session.execute(select(Group).where(Group.id == group_id))
        g = res.scalar_one_or_none()
        if g is None:
            raise AppError(ErrorCode.NOT_FOUND, message="Group not found.")
        return g

    async def _get_group_settings(self, group_id: uuid.UUID) -> GroupSettings:
        res = await self.session.execute(
            select(GroupSettings).where(GroupSettings.group_id == group_id)
        )
        return res.scalar_one()

    def _group_today(self, timezone: str) -> date:
        try:
            tz = ZoneInfo(timezone or "Africa/Addis_Ababa")
        except Exception:
            tz = ZoneInfo("Africa/Addis_Ababa")
        return datetime.now(tz).date()

    async def _allocate_receipt_no(self, group_id: uuid.UUID, group_no: str) -> str:
        """Lock receipt_counters, increment, return formatted receipt number."""
        counter_res = await self.session.execute(
            select(ReceiptCounter).where(ReceiptCounter.group_id == group_id).with_for_update()
        )
        counter = counter_res.scalar_one_or_none()
        if counter is None:
            counter = ReceiptCounter(group_id=group_id, last_no=0)
            self.session.add(counter)
            await self.session.flush()
            counter_res = await self.session.execute(
                select(ReceiptCounter).where(ReceiptCounter.group_id == group_id).with_for_update()
            )
            counter = counter_res.scalar_one()

        counter.last_no += 1
        await self.session.flush()
        return f"{group_no}-R{counter.last_no}"

    # ──────────────────────────────────────────────────────────────────
    # Submit
    # ──────────────────────────────────────────────────────────────────

    async def submit_payment(
        self,
        obligation_id: uuid.UUID,
        req: PaymentSubmitRequest,
        user: CurrentUser,
        ctx: MemberContext,
        *,
        for_membership_id: uuid.UUID | None = None,
    ) -> PaymentResponse:
        """Member submits for own obligation; officer can record for any member."""
        ob = await self._get_obligation(obligation_id)
        group = await self._get_group(ob.group_id)
        settings = await self._get_group_settings(ob.group_id)

        # Group scope check
        if ob.group_id != ctx.group_id:
            raise AppError(ErrorCode.NOT_FOUND)

        # Round must be open
        if ob.round.status != "open":
            raise AppError(ErrorCode.ROUND_NOT_OPEN)

        # Determine who the payment is for
        is_officer_recording = for_membership_id is not None
        if is_officer_recording:
            check_roles(ctx, {"owner", "treasurer"})
            target_membership_id = for_membership_id
        else:
            # Regular member submitting for own obligation
            if ob.membership_id != ctx.membership_id:
                raise AppError(ErrorCode.AUTH_FORBIDDEN)
            target_membership_id = ob.membership_id

        # Partial payments
        outstanding = ob.base_amount + ob.penalty_amount - ob.verified_amount
        if not settings.allow_partial_payments and req.amount < outstanding:
            raise AppError(
                ErrorCode.RULE_VIOLATION,
                message="Partial payments are not allowed for this group.",
            )
        if req.amount > outstanding:
            raise AppError(ErrorCode.OVERPAYMENT)

        # Reference required for non-cash
        if req.method in ("bank_transfer", "mobile_money") and not req.reference:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                message="A reference is required for bank transfer or mobile money.",
            )

        # paid_on not in future
        today = self._group_today(group.timezone)
        if req.paid_on > today:
            raise AppError(ErrorCode.VALIDATION_ERROR, message="paid_on cannot be in the future.")
        if req.paid_on < group.start_date:
            raise AppError(
                ErrorCode.VALIDATION_ERROR,
                message="paid_on cannot be before the group's start date.",
            )

        # Duplicate reference check (active payments only)
        if req.reference:
            dup_res = await self.session.execute(
                select(Payment).where(
                    Payment.group_id == ob.group_id,
                    Payment.method == req.method,
                    Payment.reference == req.reference,
                    Payment.status.in_(["submitted", "verified"]),
                )
            )
            if dup_res.scalar_one_or_none() is not None:
                raise AppError(ErrorCode.DUPLICATE_PAYMENT_REFERENCE)

        payment = Payment(
            id=uuid.uuid4(),
            created_at=datetime.now(UTC),
            group_id=ob.group_id,
            obligation_id=obligation_id,
            membership_id=target_membership_id,
            amount=req.amount,
            principal_amount=Decimal("0.00"),
            penalty_amount=Decimal("0.00"),
            version=1,
            method=req.method,
            paid_on=req.paid_on,
            reference=req.reference,
            note=req.note,
            submitted_by=user.user_id,
            recorded_for_member=is_officer_recording,
            status="submitted",
        )
        self.session.add(payment)
        await self.session.flush()

        if self.audit:
            await self.audit.record(
                group_id=ob.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                action="payment.submitted",
                entity_type="payment",
                entity_id=payment.id,
                after={"amount": str(req.amount), "method": req.method},
            )

        return PaymentResponse.model_validate(payment)

    # ──────────────────────────────────────────────────────────────────
    # Update (while submitted)
    # ──────────────────────────────────────────────────────────────────

    async def update_payment(
        self,
        payment_id: uuid.UUID,
        req: PaymentUpdateRequest,
        user: CurrentUser,
        ctx: MemberContext,
    ) -> PaymentResponse:
        p = await self._get_payment(payment_id)
        if p.group_id != ctx.group_id:
            raise AppError(ErrorCode.NOT_FOUND)
        if p.status != "submitted":
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                message="Only submitted payments can be edited.",
            )
        if p.submitted_by != user.user_id:
            check_roles(ctx, {"owner", "treasurer"})

        if req.amount is not None:
            p.amount = req.amount
        if req.method is not None:
            p.method = req.method
        if req.paid_on is not None:
            p.paid_on = req.paid_on
        if req.reference is not None:
            p.reference = req.reference
        if req.note is not None:
            p.note = req.note
        p.version += 1
        await self.session.flush()
        return PaymentResponse.model_validate(p)

    # ──────────────────────────────────────────────────────────────────
    # Withdraw
    # ──────────────────────────────────────────────────────────────────

    async def withdraw_payment(
        self,
        payment_id: uuid.UUID,
        user: CurrentUser,
        ctx: MemberContext,
    ) -> PaymentResponse:
        p = await self._get_payment(payment_id)
        if p.group_id != ctx.group_id:
            raise AppError(ErrorCode.NOT_FOUND)
        if p.status != "submitted":
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                message="Only submitted payments can be withdrawn.",
            )
        if p.submitted_by != user.user_id:
            raise AppError(ErrorCode.AUTH_FORBIDDEN)

        p.status = "rejected"  # withdrawn treated as rejected internally
        p.rejected_by = user.user_id
        p.rejected_at = datetime.now(UTC)
        p.rejection_reason = "Withdrawn by submitter."
        p.version += 1
        await self.session.flush()
        return PaymentResponse.model_validate(p)

    # ──────────────────────────────────────────────────────────────────
    # Verify
    # ──────────────────────────────────────────────────────────────────

    async def verify_payment(
        self,
        payment_id: uuid.UUID,
        user: CurrentUser,
        ctx: MemberContext,
    ) -> tuple[PaymentResponse, ReceiptResponse]:
        """Verify a payment with row-lock. Returns (payment, receipt)."""
        check_roles(ctx, {"owner", "treasurer"})

        # Lock the payment row
        p_res = await self.session.execute(
            select(Payment)
            .where(Payment.id == payment_id)
            .with_for_update()
            .options(selectinload(Payment.obligation).selectinload(Obligation.round))
        )
        p = p_res.scalar_one_or_none()
        if p is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if p.group_id != ctx.group_id:
            raise AppError(ErrorCode.NOT_FOUND)

        if p.status != "submitted":
            raise AppError(ErrorCode.PAYMENT_ALREADY_VERIFIED)

        # Separation of duties: verifier ≠ submitter AND verifier ≠ payer's user
        if p.submitted_by == user.user_id:
            raise AppError(ErrorCode.SELF_APPROVAL_NOT_ALLOWED)

        # Check payer's user_id
        payer_res = await self.session.execute(
            select(Membership.user_id).where(Membership.id == p.membership_id)
        )
        payer_user_id = payer_res.scalar_one_or_none()
        if payer_user_id and payer_user_id == user.user_id:
            raise AppError(ErrorCode.SELF_APPROVAL_NOT_ALLOWED)

        # Lock obligation
        ob = await self._get_obligation_locked(p.obligation_id)
        if ob.round.status != "open":
            raise AppError(ErrorCode.ROUND_NOT_OPEN)

        # Overpayment guard
        outstanding = ob.base_amount + ob.penalty_amount - ob.verified_amount
        if p.amount > outstanding:
            raise AppError(ErrorCode.OVERPAYMENT)

        # Split: principal vs penalty
        base_remaining = ob.base_amount - ob.verified_amount
        if base_remaining < Decimal("0"):
            base_remaining = Decimal("0")
        principal = min(p.amount, base_remaining)
        penalty_part = p.amount - principal

        p.principal_amount = principal
        p.penalty_amount = penalty_part

        # Update obligation
        ob.verified_amount += p.amount
        ob.version += 1
        if ob.verified_amount >= (ob.base_amount + ob.penalty_amount):
            ob.status = "paid"
            ob.paid_at = datetime.now(UTC)

        # Ledger entries
        group = await self._get_group(ob.group_id)
        ledger_svc = LedgerService(self.session)

        # Contribution entry
        await ledger_svc.post(
            PostLedgerParams(
                group_id=ob.group_id,
                entry_type="contribution",
                direction="in",
                amount=principal if principal > Decimal("0") else p.amount,
                method=p.method,
                occurred_on=p.paid_on,
                created_by=user.user_id,
                round_id=ob.round_id,
                membership_id=p.membership_id,
                payment_id=p.id,
                reference=p.reference,
            )
        )

        # Penalty entry (if any penalty portion)
        if penalty_part > Decimal("0"):
            await ledger_svc.post(
                PostLedgerParams(
                    group_id=ob.group_id,
                    entry_type="penalty",
                    direction="in",
                    amount=penalty_part,
                    method=p.method,
                    occurred_on=p.paid_on,
                    created_by=user.user_id,
                    round_id=ob.round_id,
                    membership_id=p.membership_id,
                    payment_id=p.id,
                )
            )

        # Receipt
        receipt_no = await self._allocate_receipt_no(ob.group_id, group.group_no)
        receipt = Receipt(
            id=uuid.uuid4(),
            issued_at=datetime.now(UTC),
            group_id=ob.group_id,
            payment_id=p.id,
            receipt_no=receipt_no,
            issued_by=user.user_id,
        )
        self.session.add(receipt)

        # Mark payment verified
        p.status = "verified"
        p.verified_by = user.user_id
        p.verified_at = datetime.now(UTC)
        p.version += 1

        await self.session.flush()

        if self.audit:
            await self.audit.record(
                group_id=ob.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                action="payment.verified",
                entity_type="payment",
                entity_id=p.id,
                after={"receipt_no": receipt_no, "amount": str(p.amount)},
            )

        return PaymentResponse.model_validate(p), ReceiptResponse.model_validate(receipt)

    # ──────────────────────────────────────────────────────────────────
    # Reject
    # ──────────────────────────────────────────────────────────────────

    async def reject_payment(
        self,
        payment_id: uuid.UUID,
        req: PaymentRejectRequest,
        user: CurrentUser,
        ctx: MemberContext,
    ) -> PaymentResponse:
        check_roles(ctx, {"owner", "treasurer"})

        p = await self._get_payment(payment_id)
        if p.group_id != ctx.group_id:
            raise AppError(ErrorCode.NOT_FOUND)
        if p.status != "submitted":
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                message="Only submitted payments can be rejected.",
            )
        # Separation of duties
        if p.submitted_by == user.user_id:
            raise AppError(ErrorCode.SELF_APPROVAL_NOT_ALLOWED)

        p.status = "rejected"
        p.rejected_by = user.user_id
        p.rejected_at = datetime.now(UTC)
        p.rejection_reason = req.reason
        p.version += 1
        await self.session.flush()

        if self.audit:
            await self.audit.record(
                group_id=p.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                action="payment.rejected",
                entity_type="payment",
                entity_id=p.id,
                after={"reason": req.reason},
            )

        return PaymentResponse.model_validate(p)

    # ──────────────────────────────────────────────────────────────────
    # Reverse (stub — full approval path in B11)
    # ──────────────────────────────────────────────────────────────────

    async def reverse_payment(
        self,
        payment_id: uuid.UUID,
        user: CurrentUser,
        ctx: MemberContext,
    ) -> PaymentResponse:
        """Initiate reversal. Phase 4 stub: marks reversed directly.
        Phase 5 (B11) will gate this behind an approval request.
        """
        check_roles(ctx, {"owner", "treasurer"})

        p = await self._get_payment(payment_id)
        if p.group_id != ctx.group_id:
            raise AppError(ErrorCode.NOT_FOUND)
        if p.status != "verified":
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                message="Only verified payments can be reversed.",
            )

        # Restore obligation verified_amount
        ob = await self._get_obligation_locked(p.obligation_id)
        ob.verified_amount = max(Decimal("0"), ob.verified_amount - p.amount)
        if ob.status == "paid":
            ob.status = "open"
            ob.paid_at = None
        ob.version += 1

        # Write reversal ledger entries (equal and opposite)
        await self._get_group(ob.group_id)
        ledger_svc = LedgerService(self.session)

        principal = p.principal_amount if p.principal_amount > Decimal("0") else p.amount
        await ledger_svc.post(
            PostLedgerParams(
                group_id=ob.group_id,
                entry_type="reversal",
                direction="out",
                amount=principal,
                method=p.method,
                occurred_on=datetime.now(UTC).date(),
                created_by=user.user_id,
                round_id=ob.round_id,
                membership_id=p.membership_id,
                payment_id=p.id,
                memo=f"Reversal of payment {p.id}",
            )
        )
        if p.penalty_amount > Decimal("0"):
            await ledger_svc.post(
                PostLedgerParams(
                    group_id=ob.group_id,
                    entry_type="reversal",
                    direction="out",
                    amount=p.penalty_amount,
                    method=p.method,
                    occurred_on=datetime.now(UTC).date(),
                    created_by=user.user_id,
                    round_id=ob.round_id,
                    membership_id=p.membership_id,
                    payment_id=p.id,
                    memo=f"Reversal of penalty portion of payment {p.id}",
                )
            )

        p.status = "reversed"
        p.reversed_at = datetime.now(UTC)
        p.version += 1
        await self.session.flush()

        if self.audit:
            await self.audit.record(
                group_id=p.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                action="payment.reversed",
                entity_type="payment",
                entity_id=p.id,
            )

        return PaymentResponse.model_validate(p)

    # ──────────────────────────────────────────────────────────────────
    # Link documents to payment
    # ──────────────────────────────────────────────────────────────────

    async def link_documents(
        self,
        payment_id: uuid.UUID,
        document_ids: list[uuid.UUID],
        user: CurrentUser,
        ctx: MemberContext,
    ) -> None:
        from app.models.document import Document, DocumentLink

        p = await self._get_payment(payment_id)
        if p.group_id != ctx.group_id:
            raise AppError(ErrorCode.NOT_FOUND)

        # Count existing links
        link_count_res = await self.session.execute(
            select(func.count())
            .select_from(DocumentLink)
            .where(
                DocumentLink.entity_type == "payment",
                DocumentLink.entity_id == payment_id,
            )
        )
        existing = link_count_res.scalar_one()
        if existing + len(document_ids) > 5:
            raise AppError(
                ErrorCode.RULE_VIOLATION, message="At most 5 evidence documents per payment."
            )

        for doc_id in document_ids:
            # Verify document belongs to same group
            doc_res = await self.session.execute(
                select(Document).where(Document.id == doc_id, Document.group_id == p.group_id)
            )
            doc = doc_res.scalar_one_or_none()
            if doc is None:
                raise AppError(ErrorCode.NOT_FOUND, message=f"Document {doc_id} not found.")

            link = DocumentLink(document_id=doc_id, entity_type="payment", entity_id=payment_id)
            self.session.add(link)

        await self.session.flush()

    # ──────────────────────────────────────────────────────────────────
    # Read helpers
    # ──────────────────────────────────────────────────────────────────

    async def get_payment(self, payment_id: uuid.UUID, ctx: MemberContext) -> PaymentResponse:
        p = await self._get_payment(payment_id)
        if p.group_id != ctx.group_id:
            raise AppError(ErrorCode.NOT_FOUND)
        return PaymentResponse.model_validate(p)

    async def list_payments(
        self,
        group_id: uuid.UUID,
        *,
        status: str | None = None,
        round_id: uuid.UUID | None = None,
        member_id: uuid.UUID | None = None,
        method: str | None = None,
        from_date: date | None = None,
        to_date: date | None = None,
        limit: int = 50,
        cursor: uuid.UUID | None = None,
    ) -> list[PaymentResponse]:
        q = select(Payment).where(Payment.group_id == group_id)
        if status:
            q = q.where(Payment.status == status)
        if round_id:
            ob_ids = select(Obligation.id).where(Obligation.round_id == round_id)
            q = q.where(Payment.obligation_id.in_(ob_ids))
        if member_id:
            q = q.where(Payment.membership_id == member_id)
        if method:
            q = q.where(Payment.method == method)
        if from_date:
            q = q.where(Payment.paid_on >= from_date)
        if to_date:
            q = q.where(Payment.paid_on <= to_date)
        if cursor:
            sub = select(Payment.created_at).where(Payment.id == cursor).scalar_subquery()
            q = q.where(Payment.created_at < sub)
        q = q.order_by(Payment.created_at.desc()).limit(limit)
        res = await self.session.execute(q)
        return [PaymentResponse.model_validate(p) for p in res.scalars().all()]

    async def get_receipt(self, payment_id: uuid.UUID, ctx: MemberContext) -> ReceiptResponse:
        p = await self._get_payment(payment_id)
        if p.group_id != ctx.group_id:
            raise AppError(ErrorCode.NOT_FOUND)

        res = await self.session.execute(select(Receipt).where(Receipt.payment_id == payment_id))
        receipt = res.scalar_one_or_none()
        if receipt is None:
            raise AppError(ErrorCode.NOT_FOUND, message="No receipt for this payment.")
        return ReceiptResponse.model_validate(receipt)
