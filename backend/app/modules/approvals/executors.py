"""Registered execution handlers for B11 approval actions."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.clock import Clock, today_in
from app.core.errors import AppError, ErrorCode
from app.models.approval import ApprovalRequest
from app.models.expense import Expense, Reconciliation
from app.models.group import Group
from app.models.ledger import LedgerEntry
from app.models.membership import Membership
from app.models.payment import Payment
from app.models.payout import Payout
from app.models.penalty import Penalty
from app.models.poll import RuleChange
from app.models.round import Round
from app.modules.approvals.registry import get_handler, register_handler
from app.modules.approvals.service import ApprovalService
from app.modules.documents.service import DocumentService
from app.modules.documents.storage import get_storage_backend
from app.modules.ledger.service import LedgerService
from app.modules.payments.service import PaymentService
from app.modules.payouts.service import PayoutService
from app.modules.penalties.service import PenaltyService
from app.modules.rounds.schemas import RoundCloseRequest
from app.modules.rounds.service import RoundService


class _PayoutApproveHandler:
    async def validate(self, session: AsyncSession, req: ApprovalRequest) -> None:
        payout = (
            await session.execute(select(Payout).where(Payout.id == req.subject_id))
        ).scalar_one_or_none()
        if payout is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if payout.status != "pending":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

    async def execute(
        self,
        session: AsyncSession,
        req: ApprovalRequest,
        decider_user_id: uuid.UUID,
        clock: Clock,
        audit: AuditService | None,
    ) -> dict[str, Any]:
        docs = DocumentService(session, get_storage_backend(), clock, audit)
        ledger = LedgerService(session, clock, audit)
        approvals = ApprovalService(session, clock, audit)
        svc = PayoutService(session, clock, ledger, approvals, docs, audit)
        return await svc.execute_payout_approve(
            payout_id=req.subject_id, approved_by=decider_user_id
        )


class _PaymentReverseHandler:
    async def validate(self, session: AsyncSession, req: ApprovalRequest) -> None:
        payment = (
            await session.execute(select(Payment).where(Payment.id == req.subject_id))
        ).scalar_one_or_none()
        if payment is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if payment.status != "verified":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

    async def execute(
        self,
        session: AsyncSession,
        req: ApprovalRequest,
        decider_user_id: uuid.UUID,
        clock: Clock,
        audit: AuditService | None,
    ) -> dict[str, Any]:
        docs = DocumentService(session, get_storage_backend(), clock, audit)
        ledger = LedgerService(session, clock, audit)
        svc = PaymentService(session, clock, ledger, docs, audit)
        reason = str(req.payload.get("reason") or req.reason or "Approved reversal")
        return await svc.execute_payment_reversal(
            payment_id=req.subject_id, executed_by=decider_user_id, reason=reason
        )


class _PenaltyWaiveHandler:
    async def validate(self, session: AsyncSession, req: ApprovalRequest) -> None:
        pen = (
            await session.execute(select(Penalty).where(Penalty.id == req.subject_id))
        ).scalar_one_or_none()
        if pen is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if pen.status != "applied":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

    async def execute(
        self,
        session: AsyncSession,
        req: ApprovalRequest,
        decider_user_id: uuid.UUID,
        clock: Clock,
        audit: AuditService | None,
    ) -> dict[str, Any]:
        approvals = ApprovalService(session, clock, audit)
        svc = PenaltyService(session, clock, approvals, audit)
        reason = str(req.payload.get("reason") or req.reason or "Approved waiver")
        return await svc.execute_waive(
            penalty_id=req.subject_id,
            approval_request_id=req.id,
            waived_by=decider_user_id,
            reason=reason,
        )


class _MemberRemoveHandler:
    async def validate(self, session: AsyncSession, req: ApprovalRequest) -> None:
        member = (
            await session.execute(select(Membership).where(Membership.id == req.subject_id))
        ).scalar_one_or_none()
        if member is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if member.status in ("removed", "left"):
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

    async def execute(
        self,
        session: AsyncSession,
        req: ApprovalRequest,
        decider_user_id: uuid.UUID,
        clock: Clock,
        audit: AuditService | None,
    ) -> dict[str, Any]:
        member = (
            await session.execute(
                select(Membership).where(Membership.id == req.subject_id).with_for_update()
            )
        ).scalar_one()
        member.status = "removed"
        member.left_at = clock.now()
        member.status_reason = str(req.payload.get("reason") or req.reason or "Removed by approval")
        member.version += 1
        await session.flush()
        if audit:
            await audit.log(
                action="member.remove",
                entity_type="membership",
                entity_id=member.id,
                group_id=member.group_id,
                actor_user_id=decider_user_id,
                after={"approval_request_id": str(req.id), "reason": member.status_reason},
            )
        return {"membership_id": str(member.id), "status": "removed"}


class _RoundCloseOverrideHandler:
    async def validate(self, session: AsyncSession, req: ApprovalRequest) -> None:
        rnd = (
            await session.execute(select(Round).where(Round.id == req.subject_id))
        ).scalar_one_or_none()
        if rnd is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if rnd.status != "open":
            raise AppError(ErrorCode.ROUND_NOT_OPEN)

    async def execute(
        self,
        session: AsyncSession,
        req: ApprovalRequest,
        decider_user_id: uuid.UUID,
        clock: Clock,
        audit: AuditService | None,
    ) -> dict[str, Any]:
        from app.core.auth import CurrentUser

        reason = str(req.payload.get("reason") or req.reason or "Approved close override")
        svc = RoundService(session, audit, clock=clock)
        res = await svc.close_round(
            req.subject_id,
            CurrentUser(user_id=decider_user_id),
            RoundCloseRequest(override=True, override_reason=reason),
        )
        return {"round_id": str(res.id), "status": res.status}


class _ExpensePostHandler:
    async def validate(self, session: AsyncSession, req: ApprovalRequest) -> None:
        exp = (
            await session.execute(select(Expense).where(Expense.id == req.subject_id))
        ).scalar_one_or_none()
        if exp is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if exp.status != "pending":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

    async def execute(
        self,
        session: AsyncSession,
        req: ApprovalRequest,
        decider_user_id: uuid.UUID,
        clock: Clock,
        audit: AuditService | None,
    ) -> dict[str, Any]:
        from app.modules.expenses.service import ExpenseReconciliationService

        docs = DocumentService(session, get_storage_backend(), clock, audit)
        ledger = LedgerService(session, clock, audit)
        approvals = ApprovalService(session, clock, audit)
        svc = ExpenseReconciliationService(session, clock, ledger, approvals, docs, audit)
        return await svc.execute_expense_post(expense_id=req.subject_id, decided_by=decider_user_id)


class _LedgerAdjustmentHandler:
    async def validate(self, session: AsyncSession, req: ApprovalRequest) -> None:
        if req.subject_type == "reconciliation":
            rec = (
                await session.execute(
                    select(Reconciliation).where(Reconciliation.id == req.subject_id)
                )
            ).scalar_one_or_none()
            if rec is None:
                raise AppError(ErrorCode.NOT_FOUND)
            if rec.status != "open":
                raise AppError(ErrorCode.INVALID_STATE_TRANSITION)
        elif req.subject_type == "ledger_entry":
            orig = (
                await session.execute(select(LedgerEntry).where(LedgerEntry.id == req.subject_id))
            ).scalar_one_or_none()
            if orig is None:
                raise AppError(ErrorCode.NOT_FOUND)

    async def execute(
        self,
        session: AsyncSession,
        req: ApprovalRequest,
        decider_user_id: uuid.UUID,
        clock: Clock,
        audit: AuditService | None,
    ) -> dict[str, Any]:
        if req.subject_type == "reconciliation":
            from app.modules.expenses.service import ExpenseReconciliationService

            docs = DocumentService(session, get_storage_backend(), clock, audit)
            ledger = LedgerService(session, clock, audit)
            approvals = ApprovalService(session, clock, audit)
            svc = ExpenseReconciliationService(session, clock, ledger, approvals, docs, audit)
            return await svc.execute_reconciliation_resolution(
                reconciliation_id=req.subject_id,
                decided_by=decider_user_id,
                resolution="adjustment",
                method=str(req.payload.get("method") or "cash"),
                memo=str(req.payload.get("memo") or "Reconciliation adjustment"),
            )

        ledger = LedgerService(session, clock, audit)
        group = (await session.execute(select(Group).where(Group.id == req.group_id))).scalar_one()
        occ_raw = req.payload.get("occurred_on")
        occurred = date.fromisoformat(str(occ_raw)) if occ_raw else today_in(clock, group.timezone)
        rev_raw = req.payload.get("reverses_entry_id")
        rev_id = uuid.UUID(str(rev_raw)) if rev_raw else None
        entry = await ledger.post(
            group_id=req.group_id,
            entry_type="reversal" if rev_id else "adjustment",
            direction=str(req.payload["direction"]),
            amount=Decimal(str(req.payload["amount"])),
            method=str(req.payload["method"]),
            occurred_on=occurred,
            created_by=decider_user_id,
            actor_role="approval_executor",
            reverses_entry_id=rev_id,
            reference=str(req.payload["reference"]) if req.payload.get("reference") else None,
            memo=str(req.payload.get("memo") or req.reason or "Ledger adjustment"),
        )
        return {"ledger_entry_id": str(entry.id), "entry_no": entry.entry_no}


class _ReconciliationAcceptHandler:
    async def validate(self, session: AsyncSession, req: ApprovalRequest) -> None:
        rec = (
            await session.execute(select(Reconciliation).where(Reconciliation.id == req.subject_id))
        ).scalar_one_or_none()
        if rec is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if rec.status != "open":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

    async def execute(
        self,
        session: AsyncSession,
        req: ApprovalRequest,
        decider_user_id: uuid.UUID,
        clock: Clock,
        audit: AuditService | None,
    ) -> dict[str, Any]:
        from app.modules.expenses.service import ExpenseReconciliationService

        docs = DocumentService(session, get_storage_backend(), clock, audit)
        ledger = LedgerService(session, clock, audit)
        approvals = ApprovalService(session, clock, audit)
        svc = ExpenseReconciliationService(session, clock, ledger, approvals, docs, audit)
        return await svc.execute_reconciliation_resolution(
            reconciliation_id=req.subject_id,
            decided_by=decider_user_id,
            resolution="accept",
            memo=str(req.payload.get("note") or req.reason or "Accepted variance"),
        )


class _RuleChangeApplyHandler:
    async def validate(self, session: AsyncSession, req: ApprovalRequest) -> None:
        rc = (
            await session.execute(select(RuleChange).where(RuleChange.id == req.subject_id))
        ).scalar_one_or_none()
        if rc is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if rc.status != "pending_application":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

    async def execute(
        self,
        session: AsyncSession,
        req: ApprovalRequest,
        decider_user_id: uuid.UUID,
        clock: Clock,
        audit: AuditService | None,
    ) -> dict[str, Any]:
        from app.modules.governance.service import GovernanceService

        approvals = ApprovalService(session, clock, audit)
        svc = GovernanceService(session, clock, approvals, audit=audit)
        return await svc.execute_apply_rule_change(
            rule_change_id=req.subject_id,
            applied_by=decider_user_id,
        )


class _GroupCloseHandler:
    async def validate(self, session: AsyncSession, req: ApprovalRequest) -> None:
        group = (
            await session.execute(select(Group).where(Group.id == req.subject_id))
        ).scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if group.status != "active":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

    async def execute(
        self,
        session: AsyncSession,
        req: ApprovalRequest,
        decider_user_id: uuid.UUID,
        clock: Clock,
        audit: AuditService | None,
    ) -> dict[str, Any]:
        from app.modules.closure.service import ClosureService

        approvals = ApprovalService(session, clock, audit)
        docs = DocumentService(session, get_storage_backend(), clock, audit)
        svc = ClosureService(session, clock, approvals, docs, audit)
        return await svc.execute_group_close(
            group_id=req.subject_id,
            closed_by=decider_user_id,
            payload=req.payload,
        )


def register_default_executors() -> None:
    """Ensure all Stage 3-5 approval action executors are registered."""
    if get_handler("payout_approve") is None:
        register_handler("payout_approve", _PayoutApproveHandler())
    if get_handler("payment_reverse") is None:
        register_handler("payment_reverse", _PaymentReverseHandler())
    if get_handler("penalty_waive") is None:
        register_handler("penalty_waive", _PenaltyWaiveHandler())
    if get_handler("member_remove") is None:
        register_handler("member_remove", _MemberRemoveHandler())
    if get_handler("round_close_override") is None:
        register_handler("round_close_override", _RoundCloseOverrideHandler())
    if get_handler("expense_post") is None:
        register_handler("expense_post", _ExpensePostHandler())
    if get_handler("ledger_adjustment") is None:
        register_handler("ledger_adjustment", _LedgerAdjustmentHandler())
    if get_handler("reconciliation_accept") is None:
        register_handler("reconciliation_accept", _ReconciliationAcceptHandler())
    if get_handler("rule_change_apply") is None:
        register_handler("rule_change_apply", _RuleChangeApplyHandler())
    if get_handler("group_close") is None:
        register_handler("group_close", _GroupCloseHandler())
