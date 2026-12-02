"""API router for Reports & Exports module B16 (D03 B16)."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import JSONResponse

from app.core.audit import AuditService
from app.core.auth import AuthUser
from app.core.clock import Clock, get_clock
from app.core.database import DbSession
from app.modules.documents.service import DocumentService
from app.modules.documents.storage import get_storage_backend
from app.modules.reports.schemas import ReportFormat, ReportJobResponse, ReportPayloadResponse
from app.modules.reports.service import ReportService

router = APIRouter(tags=["reports"])


def get_report_service(
    session: DbSession,
    request: Request,
    clock: Annotated[Clock, Depends(get_clock)],
) -> ReportService:
    audit = AuditService(session, request)
    docs = DocumentService(session, get_storage_backend(), clock, audit)
    return ReportService(session, clock, docs, audit)


ReportServiceDep = Annotated[ReportService, Depends(get_report_service)]


def _to_http_response(
    result: ReportPayloadResponse | ReportJobResponse | tuple[bytes, str, str],
) -> Response:
    if isinstance(result, ReportJobResponse):
        return JSONResponse(status_code=202, content=result.model_dump(mode="json"))
    if isinstance(result, tuple):
        content, media_type, filename = result
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    return JSONResponse(status_code=200, content=result.model_dump(mode="json"))


@router.get("/groups/{group_id}/reports/collection")
async def get_collection_report(
    group_id: uuid.UUID,
    user: AuthUser,
    service: ReportServiceDep,
    round_id: uuid.UUID | None = None,
    format: ReportFormat = "json",
) -> Response:
    """Round/group collection report in JSON, PDF, or XLSX."""
    res = await service.get_collection_report(group_id, user, round_id=round_id, fmt=format)
    return _to_http_response(res)


@router.get("/groups/{group_id}/reports/outstanding")
async def get_outstanding_report(
    group_id: uuid.UUID,
    user: AuthUser,
    service: ReportServiceDep,
    format: ReportFormat = "json",
) -> Response:
    """Outstanding unpaid obligations report."""
    return _to_http_response(await service.get_outstanding_report(group_id, user, fmt=format))


@router.get("/groups/{group_id}/reports/payouts")
async def get_payouts_report(
    group_id: uuid.UUID,
    user: AuthUser,
    service: ReportServiceDep,
    format: ReportFormat = "json",
) -> Response:
    """Group payouts report."""
    return _to_http_response(await service.get_payouts_report(group_id, user, fmt=format))


@router.get("/groups/{group_id}/reports/cashbook")
async def get_cashbook_report(
    group_id: uuid.UUID,
    user: AuthUser,
    service: ReportServiceDep,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    format: ReportFormat = "json",
) -> Response:
    """Cashbook ledger statement report with running balance."""
    res = await service.get_cashbook_report(
        group_id, user, date_from=date_from, date_to=date_to, fmt=format
    )
    return _to_http_response(res)


@router.get("/groups/{group_id}/reports/punctuality")
async def get_punctuality_report(
    group_id: uuid.UUID,
    user: AuthUser,
    service: ReportServiceDep,
    format: ReportFormat = "json",
) -> Response:
    """Member punctuality and participation report."""
    return _to_http_response(await service.get_punctuality_report(group_id, user, fmt=format))


@router.get("/groups/{group_id}/reports/round/{round_no}")
async def get_round_report(
    group_id: uuid.UUID,
    round_no: int,
    user: AuthUser,
    service: ReportServiceDep,
    format: ReportFormat = "json",
) -> Response:
    """Single-round breakdown report."""
    return _to_http_response(await service.get_round_report(group_id, round_no, user, fmt=format))


@router.get("/groups/{group_id}/reports/settlement")
async def get_settlement_report(
    group_id: uuid.UUID,
    user: AuthUser,
    service: ReportServiceDep,
    format: ReportFormat = "json",
) -> Response:
    """Group settlement summary across ledger categories."""
    return _to_http_response(await service.get_settlement_report(group_id, user, fmt=format))


@router.get("/members/{member_id}/statement")
async def get_member_statement(
    member_id: uuid.UUID,
    user: AuthUser,
    service: ReportServiceDep,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    format: ReportFormat = "json",
) -> Response:
    """Member financial statement (own for member; any for officers/auditors)."""
    res = await service.get_member_statement(
        member_id, user, date_from=date_from, date_to=date_to, fmt=format
    )
    return _to_http_response(res)


@router.get("/report-jobs/{job_id}", response_model=ReportJobResponse)
async def get_report_job(
    job_id: uuid.UUID,
    user: AuthUser,
    service: ReportServiceDep,
) -> ReportJobResponse:
    """Check status & download URL for an asynchronous report job."""
    return await service.get_report_job(job_id, user)
