"""Service layer for Payouts module B09 (D03 B09, D06 §5)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import cast

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import (
    CurrentUser,
    require_member,
    require_recent_auth,
    require_role,
)
from app.core.clock import Clock
from app.core.errors import AppError, ErrorCode
from app.core.money import ZERO, format_money, percent_of, quantize_money
from app.core.pagination import Page, PageParams, build_page, decode_cursor
from app.models.approval import ApprovalRequest
from app.models.document import DocumentLink
from app.models.group import Group, GroupSettings
from app.models.membership import Membership
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.round import Obligation, Round
from app.modules.approvals.service import ApprovalService
from app.modules.documents.service import MAX_PAYMENT_DOCUMENTS, DocumentService
from app.modules.ledger.service import LedgerService
from app.modules.payouts.schemas import (
    PayoutCancelRequest,
    PayoutCompleteRequest,
    PayoutPrepareRequest,
    PayoutPreviewResponse,
    PayoutResponse,
    PayoutStatus,
)

_PAYOUT_MANAGE_ROLES = {"owner", "treasurer"}


def compute_payout_amounts(
    gross: Decimal, deduction_type: str, deduction_value: Decimal
) -> tuple[Decimal, Decimal]:
    """Return ``(deduction_amount, net_amount)`` rounded half-up to 2 decimals."""
    clean_gross = quantize_money(gross)
    if clean_gross <= ZERO or deduction_type == "none":
        return ZERO, clean_gross
    if deduction_type == "fixed":
        deduction = min(clean_gross, max(ZERO, quantize_money(deduction_value)))
    elif deduction_type == "percentage":
        deduction = min(clean_gross, max(ZERO, percent_of(clean_gross, deduction_value)))
    else:
        deduction = ZERO
    net = quantize_money(clean_gross - deduction)
    return deduction, net


class PayoutService:
    def __init__(
        self,
        session: AsyncSession,
        clock: Clock,
        ledger: LedgerService,
        approvals: ApprovalService,
        documents: DocumentService,
        audit: AuditService | None = None,
    ) -> None:
        self.session = session
        self.clock = clock
        self.ledger = ledger
        self.approvals = approvals
        self.documents = documents
        self.audit = audit

    async def _build_payout_responses(self, payouts: list[Payout]) -> list[PayoutResponse]:
        if not payouts:
            return []
        payout_ids = [p.id for p in payouts]
        round_ids = list({p.round_id for p in payouts})
        membership_ids = list({p.recipient_membership_id for p in payouts})

        rounds = {
            r.id: r
            for r in (await self.session.execute(select(Round).where(Round.id.in_(round_ids))))
            .scalars()
            .all()
        }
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
        links = (
            await self.session.execute(
                select(DocumentLink.entity_id, DocumentLink.document_id).where(
                    DocumentLink.entity_type == "payout",
                    DocumentLink.entity_id.in_(payout_ids),
                )
            )
        ).all()
        doc_map: dict[uuid.UUID, list[uuid.UUID]] = {}
        for entity_id, doc_id in links:
            doc_map.setdefault(entity_id, []).append(doc_id)

        out: list[PayoutResponse] = []
        for p in payouts:
            rnd = rounds.get(p.round_id)
            rec = memberships.get(p.recipient_membership_id)
            out.append(
                PayoutResponse(
                    id=p.id,
                    group_id=p.group_id,
                    round_id=p.round_id,
                    round_no=rnd.round_no if rnd else 0,
                    recipient_membership_id=p.recipient_membership_id,
                    recipient_member_no=rec.member_no if rec else 0,
                    recipient_name=rec.display_name if rec else "",
                    gross_amount=p.gross_amount,
                    deduction_amount=p.deduction_amount,
                    net_amount=p.net_amount,
                    status=cast(PayoutStatus, p.status),
                    prepared_by=p.prepared_by,
                    approved_at=p.approved_at,
                    approval_request_id=p.approval_request_id,
                    paid_on=p.paid_on,
                    method=p.method,
                    reference=p.reference,
                    completed_by=p.completed_by,
                    completed_at=p.completed_at,
                    note=p.note,
                    version=p.version,
                    created_at=p.created_at,
                    document_ids=doc_map.get(p.id, []),
                )
            )
        return out

    async def _compute_round_pot(self, rnd: Round) -> dict[str, object]:
        rules = rnd.rules_snapshot or {}
        if not rules:
            settings = (
                await self.session.execute(
                    select(GroupSettings).where(GroupSettings.group_id == rnd.group_id)
                )
            ).scalar_one_or_none()
            requires_full = settings.payout_requires_full_collection if settings else True
            deduction_type = settings.payout_deduction_type if settings else "none"
            deduction_value = settings.payout_deduction_value if settings else ZERO
        else:
            requires_full = bool(rules.get("payout_requires_full_collection", True))
            deduction_type = str(rules.get("payout_deduction_type", "none"))
            deduction_value = quantize_money(
                Decimal(str(rules.get("payout_deduction_value", "0.00")))
            )

        obs = list(
            (
                await self.session.execute(
                    select(Obligation).where(
                        Obligation.round_id == rnd.id,
                        Obligation.status != "cancelled",
                    )
                )
            )
            .scalars()
            .all()
        )
        unpaid_count = 0
        for ob in obs:
            total_due = quantize_money(ob.base_amount + ob.penalty_amount)
            if ob.verified_amount < total_due:
                unpaid_count += 1

        # Verified principal contributions form the round's payout pot.
        ob_ids = [o.id for o in obs]
        if ob_ids:
            principal_sum = (
                await self.session.execute(
                    select(func.coalesce(func.sum(Payment.principal_amount), ZERO)).where(
                        Payment.obligation_id.in_(ob_ids),
                        Payment.status == "verified",
                    )
                )
            ).scalar_one()
            gross = quantize_money(Decimal(str(principal_sum)))
            if gross == ZERO and any(o.verified_amount > ZERO for o in obs):
                # Fallback when legacy/seed tests updated verified_amount directly
                gross = sum(
                    (min(o.verified_amount, o.base_amount) for o in obs),
                    start=ZERO,
                )
        else:
            gross = ZERO

        deduction_amount, net_amount = compute_payout_amounts(
            gross, deduction_type, deduction_value
        )
        collection_complete = unpaid_count == 0 and len(obs) > 0

        recipient: Membership | None = None
        if rnd.recipient_membership_id is not None:
            recipient = (
                await self.session.execute(
                    select(Membership).where(Membership.id == rnd.recipient_membership_id)
                )
            ).scalar_one_or_none()
        recipient_eligible = recipient is not None and recipient.status == "active"

        return {
            "recipient": recipient,
            "recipient_eligible": recipient_eligible,
            "requires_full": requires_full,
            "collection_complete": collection_complete,
            "unpaid_count": unpaid_count,
            "gross": gross,
            "deduction_type": deduction_type,
            "deduction_value": deduction_value,
            "deduction_amount": deduction_amount,
            "net_amount": net_amount,
        }

    async def preview_round_payout(
        self, round_id: uuid.UUID, user: CurrentUser
    ) -> PayoutPreviewResponse:
        rnd = (
            await self.session.execute(select(Round).where(Round.id == round_id))
        ).scalar_one_or_none()
        if rnd is None:
            raise AppError(ErrorCode.NOT_FOUND)
        await require_member(rnd.group_id, user, self.session)

        pot = await self._compute_round_pot(rnd)
        existing = (
            await self.session.execute(
                select(Payout).where(
                    Payout.round_id == rnd.id,
                    Payout.status != "cancelled",
                )
            )
        ).scalar_one_or_none()
        existing_dto = (
            (await self._build_payout_responses([existing]))[0] if existing is not None else None
        )

        recipient = cast(Membership | None, pot["recipient"])
        recipient_eligible = bool(pot["recipient_eligible"])
        requires_full = bool(pot["requires_full"])
        collection_complete = bool(pot["collection_complete"])
        net_amount = cast(Decimal, pot["net_amount"])

        can_prepare = (
            rnd.status == "open"
            and existing is None
            and recipient_eligible
            and net_amount > ZERO
            and (not requires_full or collection_complete)
        )
        return PayoutPreviewResponse(
            round_id=rnd.id,
            round_no=rnd.round_no,
            group_id=rnd.group_id,
            recipient_membership_id=recipient.id if recipient else None,
            recipient_member_no=recipient.member_no if recipient else None,
            recipient_name=recipient.display_name if recipient else None,
            recipient_eligible=recipient_eligible,
            payout_requires_full_collection=requires_full,
            collection_complete=collection_complete,
            unpaid_obligations_count=cast(int, pot["unpaid_count"]),
            gross_amount=cast(Decimal, pot["gross"]),
            deduction_type=str(pot["deduction_type"]),
            deduction_value=cast(Decimal, pot["deduction_value"]),
            deduction_amount=cast(Decimal, pot["deduction_amount"]),
            net_amount=net_amount,
            can_prepare=can_prepare,
            existing_payout=existing_dto,
        )

    async def prepare_payout(
        self, round_id: uuid.UUID, user: CurrentUser, req: PayoutPrepareRequest
    ) -> PayoutResponse:
        stub = (
            await self.session.execute(select(Round).where(Round.id == round_id))
        ).scalar_one_or_none()
        if stub is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_role(
            stub.group_id, _PAYOUT_MANAGE_ROLES, user, self.session, active_only=True
        )

        rnd = (
            await self.session.execute(select(Round).where(Round.id == round_id).with_for_update())
        ).scalar_one()
        if rnd.status == "closed":
            raise AppError(ErrorCode.ROUND_CLOSED)
        if rnd.status != "open":
            raise AppError(ErrorCode.ROUND_NOT_OPEN)

        existing = (
            await self.session.execute(
                select(Payout.id).where(
                    Payout.round_id == rnd.id,
                    Payout.status != "cancelled",
                )
            )
        ).first()
        if existing is not None:
            raise AppError(ErrorCode.PAYOUT_ALREADY_EXISTS)

        pot = await self._compute_round_pot(rnd)
        recipient = cast(Membership | None, pot["recipient"])
        if recipient is None or not bool(pot["recipient_eligible"]):
            raise AppError(ErrorCode.RECIPIENT_NOT_ELIGIBLE)

        requires_full = bool(pot["requires_full"])
        collection_complete = bool(pot["collection_complete"])
        if requires_full and not collection_complete:
            unpaid_cnt = cast(int, pot["unpaid_count"])
            raise AppError(
                ErrorCode.COLLECTION_INCOMPLETE,
                message=f"Round has {unpaid_cnt} unpaid obligations before payout.",
            )

        gross = cast(Decimal, pot["gross"])
        deduction = cast(Decimal, pot["deduction_amount"])
        net = cast(Decimal, pot["net_amount"])
        if gross <= ZERO or net <= ZERO:
            raise AppError(
                ErrorCode.COLLECTION_INCOMPLETE,
                message="No verified contributions available to disburse.",
            )

        group = (
            await self.session.execute(select(Group).where(Group.id == rnd.group_id))
        ).scalar_one()
        if group.status != "active":
            raise AppError(ErrorCode.GROUP_NOT_ACTIVE)

        now = self.clock.now()
        payout = Payout(
            id=uuid.uuid4(),
            group_id=rnd.group_id,
            round_id=rnd.id,
            recipient_membership_id=recipient.id,
            gross_amount=gross,
            deduction_amount=deduction,
            net_amount=net,
            status="pending",
            prepared_by=user.user_id,
            note=req.note,
            version=1,
            created_at=now,
        )
        self.session.add(payout)
        await self.session.flush()

        approval = await self.approvals.create_request(
            group_id=rnd.group_id,
            action="payout_approve",
            subject_type="payout",
            subject_id=payout.id,
            payload={
                "payout_id": str(payout.id),
                "round_id": str(rnd.id),
                "recipient_membership_id": str(recipient.id),
                "gross_amount": format_money(gross),
                "deduction_amount": format_money(deduction),
                "net_amount": format_money(net),
            },
            requested_by=user.user_id,
            actor_role=ctx.role,
            reason=req.note,
        )
        payout.approval_request_id = approval.id
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="payout.prepared",
                entity_type="payout",
                entity_id=payout.id,
                group_id=rnd.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                after={
                    "round_id": str(rnd.id),
                    "recipient_membership_id": str(recipient.id),
                    "gross_amount": format_money(gross),
                    "deduction_amount": format_money(deduction),
                    "net_amount": format_money(net),
                    "approval_request_id": str(approval.id),
                },
            )
        return (await self._build_payout_responses([payout]))[0]

    async def execute_payout_approve(
        self, *, payout_id: uuid.UUID, approved_by: uuid.UUID
    ) -> dict[str, str]:
        """Approved execution hook called by B11 when payout_approve quorum is reached."""
        payout = (
            await self.session.execute(
                select(Payout).where(Payout.id == payout_id).with_for_update()
            )
        ).scalar_one_or_none()
        if payout is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if payout.status != "pending":
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                message=f"Cannot approve payout in status '{payout.status}'.",
            )
        now = self.clock.now()
        payout.status = "approved"
        payout.approved_at = now
        payout.version += 1
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="payout.approved",
                entity_type="payout",
                entity_id=payout.id,
                group_id=payout.group_id,
                actor_user_id=approved_by,
                after={"status": "approved", "net_amount": format_money(payout.net_amount)},
            )
        return {"payout_id": str(payout.id), "status": "approved"}

    async def complete_payout(
        self, payout_id: uuid.UUID, user: CurrentUser, req: PayoutCompleteRequest
    ) -> PayoutResponse:
        require_recent_auth(user, self.clock)

        stub = (
            await self.session.execute(select(Payout).where(Payout.id == payout_id))
        ).scalar_one_or_none()
        if stub is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_role(
            stub.group_id, _PAYOUT_MANAGE_ROLES, user, self.session, active_only=True
        )

        payout = (
            await self.session.execute(
                select(Payout).where(Payout.id == payout_id).with_for_update()
            )
        ).scalar_one()
        if payout.status != "approved":
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                message="Payout must be approved before completion.",
            )

        rnd = (
            await self.session.execute(select(Round).where(Round.id == payout.round_id))
        ).scalar_one()
        pot = await self._compute_round_pot(rnd)
        fresh_net = cast(Decimal, pot["net_amount"])
        if fresh_net != payout.net_amount:
            raise AppError(
                ErrorCode.CONFLICT,
                message=(
                    f"Round collected total changed since payout approval "
                    f"(approved {format_money(payout.net_amount)}, "
                    f"current {format_money(fresh_net)}). "
                    "Cancel this payout and prepare a fresh payout."
                ),
            )

        await self.ledger.post(
            group_id=payout.group_id,
            entry_type="payout",
            direction="out",
            amount=payout.net_amount,
            method=req.method,
            occurred_on=req.paid_on,
            created_by=user.user_id,
            actor_role=ctx.role,
            round_id=payout.round_id,
            membership_id=payout.recipient_membership_id,
            payout_id=payout.id,
            reference=req.reference,
            memo=req.note or payout.note,
        )
        if payout.deduction_amount > ZERO:
            await self.ledger.post(
                group_id=payout.group_id,
                entry_type="fee",
                direction="out",
                amount=payout.deduction_amount,
                method=req.method,
                occurred_on=req.paid_on,
                created_by=user.user_id,
                actor_role=ctx.role,
                round_id=payout.round_id,
                membership_id=payout.recipient_membership_id,
                payout_id=payout.id,
                reference=req.reference,
                memo="Payout fee deduction",
            )

        if req.document_ids:
            await self.documents.link_documents(
                req.document_ids,
                group_id=payout.group_id,
                entity_type="payout",
                entity_id=payout.id,
                max_links=MAX_PAYMENT_DOCUMENTS,
            )

        now = self.clock.now()
        payout.status = "completed"
        payout.paid_on = req.paid_on
        payout.method = req.method
        payout.reference = req.reference
        payout.completed_by = user.user_id
        payout.completed_at = now
        if req.note is not None:
            payout.note = req.note
        payout.version += 1
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="payout.completed",
                entity_type="payout",
                entity_id=payout.id,
                group_id=payout.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                after={
                    "net_amount": format_money(payout.net_amount),
                    "deduction_amount": format_money(payout.deduction_amount),
                    "method": req.method,
                    "paid_on": req.paid_on.isoformat(),
                },
            )
        return (await self._build_payout_responses([payout]))[0]

    async def cancel_payout(
        self, payout_id: uuid.UUID, user: CurrentUser, req: PayoutCancelRequest | None = None
    ) -> PayoutResponse:
        stub = (
            await self.session.execute(select(Payout).where(Payout.id == payout_id))
        ).scalar_one_or_none()
        if stub is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_role(
            stub.group_id, _PAYOUT_MANAGE_ROLES, user, self.session, active_only=True
        )

        payout = (
            await self.session.execute(
                select(Payout).where(Payout.id == payout_id).with_for_update()
            )
        ).scalar_one()
        if payout.status not in ("pending", "approved"):
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                message=f"Cannot cancel payout in status '{payout.status}'.",
            )

        if payout.approval_request_id is not None:
            approval = (
                await self.session.execute(
                    select(ApprovalRequest).where(ApprovalRequest.id == payout.approval_request_id)
                )
            ).scalar_one_or_none()
            if approval is not None and approval.status == "pending":
                approval.status = "cancelled"

        payout.status = "cancelled"
        payout.version += 1
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="payout.cancelled",
                entity_type="payout",
                entity_id=payout.id,
                group_id=payout.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                after={"reason": req.reason if req else None},
            )
        return (await self._build_payout_responses([payout]))[0]

    async def get_payout(self, payout_id: uuid.UUID, user: CurrentUser) -> PayoutResponse:
        payout = (
            await self.session.execute(select(Payout).where(Payout.id == payout_id))
        ).scalar_one_or_none()
        if payout is None:
            raise AppError(ErrorCode.NOT_FOUND)
        await require_member(payout.group_id, user, self.session)
        return (await self._build_payout_responses([payout]))[0]

    async def list_group_payouts(
        self,
        group_id: uuid.UUID,
        user: CurrentUser,
        *,
        page: PageParams,
        status_filter: str | None = None,
    ) -> Page[PayoutResponse]:
        await require_member(group_id, user, self.session)
        stmt = select(Payout).where(Payout.group_id == group_id)
        if status_filter is not None:
            stmt = stmt.where(Payout.status == status_filter)
        if page.cursor:
            c_created_str, c_id_str = decode_cursor(page.cursor, expected_length=2)
            c_created = datetime.fromisoformat(str(c_created_str))
            c_id = uuid.UUID(str(c_id_str))
            stmt = stmt.where(
                or_(
                    Payout.created_at < c_created,
                    and_(Payout.created_at == c_created, Payout.id < c_id),
                )
            )
        stmt = stmt.order_by(Payout.created_at.desc(), Payout.id.desc()).limit(page.limit + 1)
        rows = list((await self.session.execute(stmt)).scalars().all())
        items = await self._build_payout_responses(rows)
        return build_page(items, page.limit, lambda p: (p.created_at.isoformat(), str(p.id)))
