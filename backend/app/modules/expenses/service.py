"""Service layer for Expenses & Reconciliations B10b (D03 B10, D06 §5)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import cast

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import CurrentUser, require_role
from app.core.clock import Clock, today_in
from app.core.errors import AppError, ErrorCode
from app.core.money import ZERO, format_money, quantize_money
from app.core.pagination import Page, PageParams, build_page, decode_cursor
from app.models.approval import ApprovalRequest
from app.models.document import DocumentLink
from app.models.expense import Expense, Reconciliation, ReconciliationLine
from app.models.group import Group
from app.modules.approvals.schemas import ApprovalRequestResponse
from app.modules.approvals.service import ApprovalService
from app.modules.documents.service import MAX_PAYMENT_DOCUMENTS, DocumentService
from app.modules.expenses.schemas import (
    ExpenseCreateRequest,
    ExpenseResponse,
    ExpenseStatus,
    ReconciliationCreateRequest,
    ReconciliationLineResponse,
    ReconciliationResolveRequest,
    ReconciliationResponse,
    ReconciliationStatus,
)
from app.modules.ledger.schemas import PaymentMethod
from app.modules.ledger.service import LedgerService

_OFFICER_MANAGE = {"owner", "treasurer"}
_FULL_READ = {"owner", "treasurer", "secretary", "auditor"}


class ExpenseReconciliationService:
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

    async def _build_expense_responses(self, rows: list[Expense]) -> list[ExpenseResponse]:
        if not rows:
            return []
        ids = [e.id for e in rows]
        links = (
            await self.session.execute(
                select(DocumentLink.entity_id, DocumentLink.document_id).where(
                    DocumentLink.entity_type == "expense",
                    DocumentLink.entity_id.in_(ids),
                )
            )
        ).all()
        doc_map: dict[uuid.UUID, list[uuid.UUID]] = {}
        for entity_id, doc_id in links:
            doc_map.setdefault(entity_id, []).append(doc_id)
        return [
            ExpenseResponse(
                id=e.id,
                group_id=e.group_id,
                title=e.title,
                category=e.category,
                amount=e.amount,
                incurred_on=e.incurred_on,
                payee=e.payee,
                method=e.method,
                status=cast(ExpenseStatus, e.status),
                requested_by=e.requested_by,
                decided_by=e.decided_by,
                decided_at=e.decided_at,
                decision_note=e.decision_note,
                ledger_entry_id=e.ledger_entry_id,
                approval_request_id=e.approval_request_id,
                created_at=e.created_at,
                document_ids=doc_map.get(e.id, []),
            )
            for e in rows
        ]

    async def create_expense(
        self, group_id: uuid.UUID, user: CurrentUser, req: ExpenseCreateRequest
    ) -> ExpenseResponse:
        ctx = await require_role(group_id, _OFFICER_MANAGE, user, self.session, active_only=True)
        group = (
            await self.session.execute(select(Group).where(Group.id == group_id))
        ).scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if group.status != "active":
            raise AppError(ErrorCode.GROUP_NOT_ACTIVE)

        available = await self.ledger.method_balance(group_id, req.method)
        if available < req.amount:
            raise AppError(
                ErrorCode.INSUFFICIENT_FUNDS,
                message=(
                    f"Insufficient {req.method} balance ({format_money(available)}) "
                    f"for expense {format_money(req.amount)}."
                ),
            )

        now = self.clock.now()
        exp = Expense(
            id=uuid.uuid4(),
            group_id=group_id,
            title=req.title,
            category=req.category,
            amount=quantize_money(req.amount),
            incurred_on=req.incurred_on,
            payee=req.payee,
            method=req.method,
            status="pending",
            requested_by=user.user_id,
            created_at=now,
        )
        self.session.add(exp)
        await self.session.flush()

        if req.document_ids:
            await self.documents.link_documents(
                req.document_ids,
                group_id=group_id,
                entity_type="expense",
                entity_id=exp.id,
                max_links=MAX_PAYMENT_DOCUMENTS,
            )

        approval = await self.approvals.create_request(
            group_id=group_id,
            action="expense_post",
            subject_type="expense",
            subject_id=exp.id,
            payload={
                "expense_id": str(exp.id),
                "title": exp.title,
                "amount": format_money(exp.amount),
                "method": exp.method,
            },
            requested_by=user.user_id,
            actor_role=ctx.role,
            reason=exp.title,
        )
        exp.approval_request_id = approval.id
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="expense.requested",
                entity_type="expense",
                entity_id=exp.id,
                group_id=group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                after={
                    "title": exp.title,
                    "amount": format_money(exp.amount),
                    "method": exp.method,
                },
            )
        return (await self._build_expense_responses([exp]))[0]

    async def execute_expense_post(
        self, *, expense_id: uuid.UUID, decided_by: uuid.UUID
    ) -> dict[str, str]:
        exp = (
            await self.session.execute(
                select(Expense).where(Expense.id == expense_id).with_for_update()
            )
        ).scalar_one_or_none()
        if exp is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if exp.status != "pending":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        entry = await self.ledger.post(
            group_id=exp.group_id,
            entry_type="expense",
            direction="out",
            amount=exp.amount,
            method=exp.method,
            occurred_on=exp.incurred_on,
            created_by=decided_by,
            actor_role="approval_executor",
            expense_id=exp.id,
            memo=exp.title,
        )
        now = self.clock.now()
        exp.status = "posted"
        exp.decided_by = decided_by
        exp.decided_at = now
        exp.ledger_entry_id = entry.id
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="expense.posted",
                entity_type="expense",
                entity_id=exp.id,
                group_id=exp.group_id,
                actor_user_id=decided_by,
                after={"ledger_entry_id": str(entry.id), "amount": format_money(exp.amount)},
            )
        return {"expense_id": str(exp.id), "status": "posted", "ledger_entry_id": str(entry.id)}

    async def cancel_expense(self, expense_id: uuid.UUID, user: CurrentUser) -> ExpenseResponse:
        exp = (
            await self.session.execute(
                select(Expense).where(Expense.id == expense_id).with_for_update()
            )
        ).scalar_one_or_none()
        if exp is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_role(
            exp.group_id, _OFFICER_MANAGE, user, self.session, active_only=True
        )
        if exp.status != "pending":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        if exp.approval_request_id is not None:
            approval = (
                await self.session.execute(
                    select(ApprovalRequest).where(ApprovalRequest.id == exp.approval_request_id)
                )
            ).scalar_one_or_none()
            if approval is not None and approval.status == "pending":
                approval.status = "cancelled"

        exp.status = "cancelled"
        await self.session.flush()
        if self.audit:
            await self.audit.log(
                action="expense.cancelled",
                entity_type="expense",
                entity_id=exp.id,
                group_id=exp.group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
            )
        return (await self._build_expense_responses([exp]))[0]

    async def list_expenses(
        self,
        group_id: uuid.UUID,
        user: CurrentUser,
        *,
        page: PageParams,
        status_filter: str | None = None,
    ) -> Page[ExpenseResponse]:
        await require_role(group_id, _FULL_READ, user, self.session)
        stmt = select(Expense).where(Expense.group_id == group_id)
        if status_filter:
            stmt = stmt.where(Expense.status == status_filter)
        if page.cursor:
            c_created_str, c_id_str = decode_cursor(page.cursor, expected_length=2)
            c_created = datetime.fromisoformat(str(c_created_str))
            c_id = uuid.UUID(str(c_id_str))
            stmt = stmt.where(
                or_(
                    Expense.created_at < c_created,
                    and_(Expense.created_at == c_created, Expense.id < c_id),
                )
            )
        stmt = stmt.order_by(Expense.created_at.desc(), Expense.id.desc()).limit(page.limit + 1)
        rows = list((await self.session.execute(stmt)).scalars().all())
        items = await self._build_expense_responses(rows)
        return build_page(items, page.limit, lambda e: (e.created_at.isoformat(), str(e.id)))

    async def get_expense(self, expense_id: uuid.UUID, user: CurrentUser) -> ExpenseResponse:
        exp = (
            await self.session.execute(select(Expense).where(Expense.id == expense_id))
        ).scalar_one_or_none()
        if exp is None:
            raise AppError(ErrorCode.NOT_FOUND)
        await require_role(exp.group_id, _FULL_READ, user, self.session)
        return (await self._build_expense_responses([exp]))[0]

    # --- Reconciliations ---

    async def _build_reconciliation_responses(
        self, rows: list[Reconciliation]
    ) -> list[ReconciliationResponse]:
        if not rows:
            return []
        rec_ids = [r.id for r in rows]
        lines = list(
            (
                await self.session.execute(
                    select(ReconciliationLine).where(
                        ReconciliationLine.reconciliation_id.in_(rec_ids)
                    )
                )
            )
            .scalars()
            .all()
        )
        line_map: dict[uuid.UUID, list[ReconciliationLineResponse]] = {}
        for line in lines:
            line_map.setdefault(line.reconciliation_id, []).append(
                ReconciliationLineResponse(
                    method=cast(PaymentMethod, line.method),
                    ledger_amount=line.ledger_amount,
                    counted_amount=line.counted_amount,
                )
            )
        return [
            ReconciliationResponse(
                id=r.id,
                group_id=r.group_id,
                as_of=r.as_of,
                round_id=r.round_id,
                ledger_balance=r.ledger_balance,
                counted_total=r.counted_total,
                difference=r.difference,
                status=cast(ReconciliationStatus, r.status),
                note=r.note,
                created_by=r.created_by,
                resolved_by=r.resolved_by,
                resolved_at=r.resolved_at,
                resolution_entry_id=r.resolution_entry_id,
                approval_request_id=r.approval_request_id,
                created_at=r.created_at,
                lines=line_map.get(r.id, []),
            )
            for r in rows
        ]

    async def create_reconciliation(
        self,
        group_id: uuid.UUID,
        user: CurrentUser,
        req: ReconciliationCreateRequest,
    ) -> ReconciliationResponse:
        ctx = await require_role(group_id, _OFFICER_MANAGE, user, self.session, active_only=True)
        group = (
            await self.session.execute(select(Group).where(Group.id == group_id))
        ).scalar_one_or_none()
        if group is None:
            raise AppError(ErrorCode.NOT_FOUND)

        as_of_date = req.as_of or today_in(self.clock, group.timezone)
        now = self.clock.now()
        seen_methods: set[str] = set()
        line_rows: list[ReconciliationLine] = []
        ledger_sum = ZERO
        counted_sum = ZERO

        for item in req.lines:
            if item.method in seen_methods:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    message=f"Duplicate method '{item.method}' in reconciliation lines.",
                )
            seen_methods.add(item.method)
            l_bal = await self.ledger.method_balance(group_id, item.method)
            c_amt = quantize_money(item.counted_amount)
            ledger_sum = quantize_money(ledger_sum + l_bal)
            counted_sum = quantize_money(counted_sum + c_amt)
            line_rows.append(
                ReconciliationLine(
                    reconciliation_id=uuid.uuid4(),
                    method=item.method,
                    ledger_amount=l_bal,
                    counted_amount=c_amt,
                )
            )

        diff = quantize_money(counted_sum - ledger_sum)
        rec = Reconciliation(
            id=uuid.uuid4(),
            group_id=group_id,
            as_of=as_of_date,
            round_id=req.round_id,
            ledger_balance=ledger_sum,
            counted_total=counted_sum,
            difference=diff,
            status="matched" if diff == ZERO else "open",
            note=req.note,
            created_by=user.user_id,
            resolved_by=user.user_id if diff == ZERO else None,
            resolved_at=now if diff == ZERO else None,
            created_at=now,
        )
        self.session.add(rec)
        await self.session.flush()

        for line in line_rows:
            line.reconciliation_id = rec.id
            self.session.add(line)
        await self.session.flush()

        if self.audit:
            await self.audit.log(
                action="reconciliation.created",
                entity_type="reconciliation",
                entity_id=rec.id,
                group_id=group_id,
                actor_user_id=user.user_id,
                actor_role=ctx.role,
                after={"status": rec.status, "difference": format_money(diff)},
            )
        return (await self._build_reconciliation_responses([rec]))[0]

    async def request_resolution(
        self,
        reconciliation_id: uuid.UUID,
        user: CurrentUser,
        req: ReconciliationResolveRequest,
    ) -> ApprovalRequestResponse:
        rec = (
            await self.session.execute(
                select(Reconciliation).where(Reconciliation.id == reconciliation_id)
            )
        ).scalar_one_or_none()
        if rec is None:
            raise AppError(ErrorCode.NOT_FOUND)
        ctx = await require_role(
            rec.group_id, _OFFICER_MANAGE, user, self.session, active_only=True
        )
        if rec.status != "open":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        if req.resolution == "adjustment":
            if req.method is None:
                raise AppError(
                    ErrorCode.VALIDATION_ERROR,
                    message="Adjustment resolution requires target payment method.",
                )
            direction = "in" if rec.difference > ZERO else "out"
            abs_diff = abs(rec.difference)
            approval = await self.approvals.create_request(
                group_id=rec.group_id,
                action="ledger_adjustment",
                subject_type="reconciliation",
                subject_id=rec.id,
                payload={
                    "reconciliation_id": str(rec.id),
                    "direction": direction,
                    "amount": format_money(abs_diff),
                    "method": req.method,
                    "memo": req.note or "Reconciliation adjustment",
                },
                requested_by=user.user_id,
                actor_role=ctx.role,
                reason=req.note or "Reconciliation difference adjustment",
            )
        else:
            approval = await self.approvals.create_request(
                group_id=rec.group_id,
                action="reconciliation_accept",
                subject_type="reconciliation",
                subject_id=rec.id,
                payload={
                    "reconciliation_id": str(rec.id),
                    "difference": format_money(rec.difference),
                    "note": req.note or "Difference accepted",
                },
                requested_by=user.user_id,
                actor_role=ctx.role,
                reason=req.note or "Accept reconciliation difference",
            )
        rec.approval_request_id = approval.id
        await self.session.flush()
        return approval

    async def execute_reconciliation_resolution(
        self,
        *,
        reconciliation_id: uuid.UUID,
        decided_by: uuid.UUID,
        resolution: str,
        method: str | None = None,
        memo: str | None = None,
    ) -> dict[str, str]:
        rec = (
            await self.session.execute(
                select(Reconciliation)
                .where(Reconciliation.id == reconciliation_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if rec is None:
            raise AppError(ErrorCode.NOT_FOUND)
        if rec.status != "open":
            raise AppError(ErrorCode.INVALID_STATE_TRANSITION)

        now = self.clock.now()
        if resolution == "adjustment":
            target_method = method or "cash"
            direction = "in" if rec.difference > ZERO else "out"
            entry = await self.ledger.post(
                group_id=rec.group_id,
                entry_type="adjustment",
                direction=direction,
                amount=abs(rec.difference),
                method=target_method,
                occurred_on=rec.as_of,
                created_by=decided_by,
                actor_role="approval_executor",
                round_id=rec.round_id,
                memo=memo or "Reconciliation adjustment",
            )
            rec.resolution_entry_id = entry.id
            rec.status = "resolved_adjusted"
        else:
            rec.status = "resolved_accepted"

        rec.resolved_by = decided_by
        rec.resolved_at = now
        await self.session.flush()
        if self.audit:
            await self.audit.log(
                action="reconciliation.resolved",
                entity_type="reconciliation",
                entity_id=rec.id,
                group_id=rec.group_id,
                actor_user_id=decided_by,
                after={"status": rec.status},
            )
        return {"reconciliation_id": str(rec.id), "status": rec.status}

    async def list_reconciliations(
        self, group_id: uuid.UUID, user: CurrentUser, *, page: PageParams
    ) -> Page[ReconciliationResponse]:
        await require_role(group_id, _FULL_READ, user, self.session)
        stmt = select(Reconciliation).where(Reconciliation.group_id == group_id)
        if page.cursor:
            c_created_str, c_id_str = decode_cursor(page.cursor, expected_length=2)
            c_created = datetime.fromisoformat(str(c_created_str))
            c_id = uuid.UUID(str(c_id_str))
            stmt = stmt.where(
                or_(
                    Reconciliation.created_at < c_created,
                    and_(Reconciliation.created_at == c_created, Reconciliation.id < c_id),
                )
            )
        stmt = stmt.order_by(Reconciliation.created_at.desc(), Reconciliation.id.desc()).limit(
            page.limit + 1
        )
        rows = list((await self.session.execute(stmt)).scalars().all())
        items = await self._build_reconciliation_responses(rows)
        return build_page(items, page.limit, lambda r: (r.created_at.isoformat(), str(r.id)))

    async def get_reconciliation(
        self, reconciliation_id: uuid.UUID, user: CurrentUser
    ) -> ReconciliationResponse:
        rec = (
            await self.session.execute(
                select(Reconciliation).where(Reconciliation.id == reconciliation_id)
            )
        ).scalar_one_or_none()
        if rec is None:
            raise AppError(ErrorCode.NOT_FOUND)
        await require_role(rec.group_id, _FULL_READ, user, self.session)
        return (await self._build_reconciliation_responses([rec]))[0]
