"""Service layer for Group Closure & Settlement B21 (D03 B21)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import CurrentUser, require_role
from app.core.clock import Clock
from app.core.errors import AppError, ErrorCode
from app.core.money import ZERO, format_money, quantize_money
from app.models.approval import ApprovalRequest
from app.models.document import DocumentLink
from app.models.expense import Reconciliation
from app.models.group import Group
from app.models.ledger import LedgerEntry
from app.models.membership import Membership
from app.models.payout import Payout
from app.models.round import Obligation, Round
from app.modules.approvals.schemas import ApprovalRequestResponse
from app.modules.approvals.service import ApprovalService
from app.modules.closure.schemas import (
    ClosureCheckItem,
    ClosureCheckResponse,
    GroupCloseRequest,
)
from app.modules.documents.service import DocumentService
from app.modules.notifications.service import NotificationService
from app.modules.reports.exporters import render_report_pdf
from app.modules.reports.schemas import ReportPayloadResponse


class ClosureService:
    def __init__(
        self,
        session: AsyncSession,
        clock: Clock,
        approvals: ApprovalService,
        documents: DocumentService,
        audit: AuditService | None = None,
    ) -> None:
        self.session = session
        self.clock = clock
        self.approvals = approvals
        self.documents = documents
        self.audit = audit

    async def _evaluate(self, group: Group) -> ClosureCheckResponse:
        open_rounds = int(
            (
                await self.session.execute(
                    select(func.count(Round.id)).where(
                        Round.group_id == group.id,
                        Round.status != "closed",
                    )
                )
            ).scalar_one()
            or 0
        )
        incomplete_payouts = int(
            (
                await self.session.execute(
                    select(func.count(Payout.id)).where(
                        Payout.group_id == group.id,
                        Payout.status.in_(["pending", "approved"]),
                    )
                )
            ).scalar_one()
            or 0
        )
        pending_approvals = int(
            (
                await self.session.execute(
                    select(func.count(ApprovalRequest.id)).where(
                        ApprovalRequest.group_id == group.id,
                        ApprovalRequest.status == "pending",
                    )
                )
            ).scalar_one()
            or 0
        )
        open_recons = int(
            (
                await self.session.execute(
                    select(func.count(Reconciliation.id)).where(
                        Reconciliation.group_id == group.id,
                        Reconciliation.status == "open",
                    )
                )
            ).scalar_one()
            or 0
        )
        arrears_row = (
            await self.session.execute(
                select(
                    func.count(Obligation.id),
                    func.coalesce(
                        func.sum(
                            Obligation.base_amount
                            + Obligation.penalty_amount
                            - Obligation.verified_amount
                        ),
                        ZERO,
                    ),
                ).where(
                    Obligation.group_id == group.id,
                    Obligation.status == "open",
                    Obligation.verified_amount < Obligation.base_amount + Obligation.penalty_amount,
                )
            )
        ).one()
        arrears_cnt = int(arrears_row[0] or 0)
        arrears_amt = quantize_money(Decimal(str(arrears_row[1] or ZERO)))

        bal_raw = (
            await self.session.execute(
                select(
                    func.coalesce(
                        func.sum(
                            case(
                                (LedgerEntry.direction == "in", LedgerEntry.amount),
                                else_=-LedgerEntry.amount,
                            )
                        ),
                        ZERO,
                    )
                ).where(LedgerEntry.group_id == group.id)
            )
        ).scalar_one()
        ledger_balance = quantize_money(Decimal(str(bal_raw or ZERO)))

        checks = [
            ClosureCheckItem(
                key="all_rounds_closed",
                passed=open_rounds == 0,
                required=True,
                note_allowed=False,
                detail=f"{open_rounds} rounds not closed." if open_rounds else "All rounds closed.",
            ),
            ClosureCheckItem(
                key="all_payouts_completed",
                passed=incomplete_payouts == 0,
                required=True,
                note_allowed=False,
                detail=(
                    f"{incomplete_payouts} payouts pending completion."
                    if incomplete_payouts
                    else "All payouts completed or cancelled."
                ),
            ),
            ClosureCheckItem(
                key="no_pending_approvals",
                passed=pending_approvals == 0,
                required=True,
                note_allowed=False,
                detail=(
                    f"{pending_approvals} approval requests still pending."
                    if pending_approvals
                    else "No pending approval requests."
                ),
            ),
            ClosureCheckItem(
                key="no_unresolved_reconciliations",
                passed=open_recons == 0,
                required=True,
                note_allowed=False,
                detail=(
                    f"{open_recons} reconciliations still open."
                    if open_recons
                    else "No unresolved reconciliations."
                ),
            ),
            ClosureCheckItem(
                key="no_outstanding_arrears",
                passed=arrears_cnt == 0,
                required=True,
                note_allowed=True,
                detail=(
                    f"{arrears_cnt} unpaid obligations ({format_money(arrears_amt)})."
                    if arrears_cnt
                    else "No outstanding arrears."
                ),
            ),
            ClosureCheckItem(
                key="ledger_balance_zero",
                passed=ledger_balance == ZERO,
                required=True,
                note_allowed=True,
                detail=(
                    f"Residual balance {format_money(ledger_balance)} requires disposition note."
                    if ledger_balance != ZERO
                    else "Ledger balance is zero."
                ),
            ),
        ]
        failing = [c.key for c in checks if not c.passed]
        hard_failing = [c.key for c in checks if not c.passed and not c.note_allowed]
        return ClosureCheckResponse(
            group_id=group.id,
            status=group.status,
            can_close=len(failing) == 0,
            can_close_with_notes=len(hard_failing) == 0,
            ledger_balance=ledger_balance,
            outstanding_arrears_count=arrears_cnt,
            outstanding_arrears_amount=arrears_amt,
            checks=checks,
            failing_checks=failing,
        )

    async def check_closure(self, group_id: uuid.UUID, user: CurrentUser) -> ClosureCheckResponse:
        await require_role(group_id, {"owner"}, user, self.session)
        group = (
            await self.session.execute(select(Group).where(Group.id == group_id))
        ).scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)
        return await self._evaluate(group)

    async def request_close(
        self, group_id: uuid.UUID, user: CurrentUser, req: GroupCloseRequest
    ) -> ApprovalRequestResponse:
        ctx = await require_role(group_id, {"owner"}, user, self.session, active_only=True)
        group = (
            await self.session.execute(select(Group).where(Group.id == group_id))
        ).scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if group.status != "active":
            raise AppError(
                ErrorCode.INVALID_STATE_TRANSITION,
                message="Only an active group can be closed.",
            )

        status_check = await self._evaluate(group)
        unresolved_blockers: list[str] = []
        for chk in status_check.checks:
            if chk.passed:
                continue
            if chk.key == "no_outstanding_arrears" and req.acknowledgment_note:
                continue
            if chk.key == "ledger_balance_zero" and req.residual_balance_note:
                continue
            unresolved_blockers.append(chk.key)

        if unresolved_blockers:
            joined = ", ".join(unresolved_blockers)
            raise AppError(
                ErrorCode.CLOSURE_BLOCKED,
                message=f"Group closure blocked by failing checks: {joined}",
            )

        approval = await self.approvals.create_request(
            group_id=group.id,
            action="group_close",
            subject_type="group",
            subject_id=group.id,
            payload={
                "group_id": str(group.id),
                "acknowledgment_note": req.acknowledgment_note,
                "residual_balance_note": req.residual_balance_note,
                "ledger_balance": format_money(status_check.ledger_balance),
            },
            requested_by=user.user_id,
            actor_role=ctx.role,
            reason=req.acknowledgment_note or req.residual_balance_note or "Close Equb group cycle",
        )

        # Notify members that closure process has started (best-effort)
        notif_svc = NotificationService(self.session, self.clock)
        members = list(
            (
                await self.session.execute(
                    select(Membership).where(
                        Membership.group_id == group.id,
                        Membership.status == "active",
                    )
                )
            )
            .scalars()
            .all()
        )
        for m in members:
            if m.user_id is None:
                continue
            await notif_svc.emit(
                user_id=m.user_id,
                group_id=group.id,
                category="group_updates",
                event_type="group.closure_started",
                template_key="notif.group.closure_started",
                params={"group_name": group.name},
                dedupe_key=f"closure_started:{approval.id}:{m.user_id}",
            )

        return approval

    async def execute_group_close(
        self,
        *,
        group_id: uuid.UUID,
        closed_by: uuid.UUID,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        group = (
            await self.session.execute(select(Group).where(Group.id == group_id).with_for_update())
        ).scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if group.status != "active":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        # Build settlement summary from ledger entries (matching B16 get_settlement_report)
        entries = list(
            (
                await self.session.execute(
                    select(LedgerEntry).where(LedgerEntry.group_id == group.id)
                )
            )
            .scalars()
            .all()
        )
        totals: dict[str, Decimal] = {}
        net_bal = ZERO
        for e in entries:
            key = f"{e.type}:{e.direction}"
            totals[key] = quantize_money(totals.get(key, ZERO) + e.amount)
            if e.direction == "in":
                net_bal = quantize_money(net_bal + e.amount)
            else:
                net_bal = quantize_money(net_bal - e.amount)

        summary: dict[str, str] = {"closing_ledger_balance": format_money(net_bal)}
        if payload.get("acknowledgment_note"):
            summary["acknowledgment_note"] = str(payload["acknowledgment_note"])
        if payload.get("residual_balance_note"):
            summary["residual_balance_note"] = str(payload["residual_balance_note"])

        report = ReportPayloadResponse(
            report_type="settlement",
            group_id=group.id,
            group_name=group.name,
            currency=group.currency,
            generated_at=self.clock.now(),
            columns=["category", "direction", "total_amount"],
            rows=[
                {
                    "category": k.split(":")[0],
                    "direction": k.split(":")[1],
                    "total_amount": format_money(v),
                }
                for k, v in sorted(totals.items())
            ],
            summary=summary,
        )
        pdf_bytes = render_report_pdf(report)
        doc = await self.documents.store_generated_document(
            group_id=group.id,
            uploaded_by=closed_by,
            kind="report",
            filename=f"settlement-{group.group_no}.pdf",
            content=pdf_bytes,
            mime="application/pdf",
        )
        self.session.add(
            DocumentLink(
                document_id=doc.id,
                entity_type="group",
                entity_id=group.id,
            )
        )

        now = self.clock.now()
        group.status = "completed"
        group.completed_at = now
        group.version += 1

        if self.audit:
            await self.audit.log(
                action="group.completed",
                entity_type="group",
                entity_id=group.id,
                group_id=group.id,
                actor_user_id=closed_by,
                after={
                    "status": "completed",
                    "settlement_document_id": str(doc.id),
                    "closing_balance": format_money(net_bal),
                },
            )

        await self.session.flush()
        return {
            "group_id": str(group.id),
            "status": "completed",
            "settlement_document_id": str(doc.id),
        }
