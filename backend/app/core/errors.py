"""Error model and global exception handlers (D03 §2).

Every error response has the same body::

    {"code", "message_key", "message", "details", "request_id"}

Clients branch on ``code`` and show text from ``message_key``. Domain modules
raise ``AppError`` (usually through a small subclass in their own
``errors.py``); the handlers here turn it into the response body.
"""

import logging
from enum import StrEnum
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"


class ErrorCode(StrEnum):
    IDEMPOTENCY_KEY_REQUIRED = "IDEMPOTENCY_KEY_REQUIRED"
    INVALID_CURSOR = "INVALID_CURSOR"
    AUTH_INVALID_TOKEN = "AUTH_INVALID_TOKEN"
    AUTH_TOKEN_EXPIRED = "AUTH_TOKEN_EXPIRED"
    AUTH_ACCOUNT_DISABLED = "AUTH_ACCOUNT_DISABLED"
    AUTH_FORBIDDEN = "AUTH_FORBIDDEN"
    MEMBERSHIP_NOT_ACTIVE = "MEMBERSHIP_NOT_ACTIVE"
    MFA_REQUIRED = "MFA_REQUIRED"
    AUTH_REAUTH_REQUIRED = "AUTH_REAUTH_REQUIRED"
    SELF_APPROVAL_NOT_ALLOWED = "SELF_APPROVAL_NOT_ALLOWED"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    IDEMPOTENCY_CONFLICT = "IDEMPOTENCY_CONFLICT"
    GROUP_NOT_ACTIVE = "GROUP_NOT_ACTIVE"
    INVALID_STATE_TRANSITION = "INVALID_STATE_TRANSITION"
    ROUND_NOT_OPEN = "ROUND_NOT_OPEN"
    ROUND_CLOSED = "ROUND_CLOSED"
    PAYMENT_ALREADY_VERIFIED = "PAYMENT_ALREADY_VERIFIED"
    DUPLICATE_PAYMENT_REFERENCE = "DUPLICATE_PAYMENT_REFERENCE"
    OVERPAYMENT = "OVERPAYMENT"
    PAYOUT_ALREADY_EXISTS = "PAYOUT_ALREADY_EXISTS"
    RECIPIENT_NOT_ELIGIBLE = "RECIPIENT_NOT_ELIGIBLE"
    INSUFFICIENT_FUNDS = "INSUFFICIENT_FUNDS"
    COLLECTION_INCOMPLETE = "COLLECTION_INCOMPLETE"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
    APPROVAL_NOT_PENDING = "APPROVAL_NOT_PENDING"
    PENALTY_ALREADY_PAID = "PENALTY_ALREADY_PAID"
    DOCUMENT_LOCKED = "DOCUMENT_LOCKED"
    POLL_CLOSED = "POLL_CLOSED"
    ALREADY_VOTED_SAME = "ALREADY_VOTED_SAME"
    QUORUM_NOT_MET = "QUORUM_NOT_MET"
    RECONCILIATION_UNRESOLVED = "RECONCILIATION_UNRESOLVED"
    CLOSURE_BLOCKED = "CLOSURE_BLOCKED"
    MEMBER_LIMIT_REACHED = "MEMBER_LIMIT_REACHED"
    DRAW_ALREADY_DONE = "DRAW_ALREADY_DONE"
    INVITATION_INVALID = "INVITATION_INVALID"
    FILE_TOO_LARGE = "FILE_TOO_LARGE"
    FILE_TYPE_NOT_ALLOWED = "FILE_TYPE_NOT_ALLOWED"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    RULE_VIOLATION = "RULE_VIOLATION"
    RATE_LIMITED = "RATE_LIMITED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


# code -> (HTTP status, message_key, default English message)
# The HTTP statuses come from the table in D03 §2. The message keys follow the
# `errors.<area>.<name>` pattern from D01 §8 and must exist in en.json/am.json.
_CATALOG: dict[ErrorCode, tuple[int, str, str]] = {
    ErrorCode.IDEMPOTENCY_KEY_REQUIRED: (
        400,
        "errors.idempotency.keyRequired",
        "The Idempotency-Key header is required.",
    ),
    ErrorCode.INVALID_CURSOR: (
        400,
        "errors.pagination.invalidCursor",
        "The page cursor is not valid.",
    ),
    ErrorCode.AUTH_INVALID_TOKEN: (
        401,
        "errors.auth.invalidToken",
        "Your session is not valid. Please sign in again.",
    ),
    ErrorCode.AUTH_TOKEN_EXPIRED: (
        401,
        "errors.auth.tokenExpired",
        "Your session has expired. Please sign in again.",
    ),
    ErrorCode.AUTH_ACCOUNT_DISABLED: (
        401,
        "errors.auth.accountDisabled",
        "This account is disabled.",
    ),
    ErrorCode.AUTH_FORBIDDEN: (403, "errors.auth.forbidden", "You are not allowed to do this."),
    ErrorCode.MEMBERSHIP_NOT_ACTIVE: (
        403,
        "errors.membership.notActive",
        "Your membership in this group is not active.",
    ),
    ErrorCode.MFA_REQUIRED: (
        403,
        "errors.auth.mfaRequired",
        "Multi-factor authentication is required.",
    ),
    ErrorCode.AUTH_REAUTH_REQUIRED: (
        403,
        "errors.auth.reauthRequired",
        "Please re-enter your password to continue.",
    ),
    ErrorCode.SELF_APPROVAL_NOT_ALLOWED: (
        403,
        "errors.approval.selfApproval",
        "You cannot approve your own request.",
    ),
    ErrorCode.NOT_FOUND: (404, "errors.common.notFound", "We could not find what you asked for."),
    ErrorCode.CONFLICT: (
        409,
        "errors.common.conflict",
        "This item was changed by someone else. Reload and try again.",
    ),
    ErrorCode.IDEMPOTENCY_CONFLICT: (
        409,
        "errors.idempotency.conflict",
        "This request key was already used with different data.",
    ),
    ErrorCode.GROUP_NOT_ACTIVE: (409, "errors.group.notActive", "This group is not active."),
    ErrorCode.INVALID_STATE_TRANSITION: (
        409,
        "errors.common.invalidStateTransition",
        "This action is not allowed in the current state.",
    ),
    ErrorCode.ROUND_NOT_OPEN: (409, "errors.round.notOpen", "This round is not open."),
    ErrorCode.ROUND_CLOSED: (409, "errors.round.closed", "This round is closed."),
    ErrorCode.PAYMENT_ALREADY_VERIFIED: (
        409,
        "errors.payment.alreadyVerified",
        "This payment was already verified.",
    ),
    ErrorCode.DUPLICATE_PAYMENT_REFERENCE: (
        409,
        "errors.payment.duplicateReference",
        "This payment reference was already used.",
    ),
    ErrorCode.OVERPAYMENT: (
        409,
        "errors.payment.overpayment",
        "The amount is more than what is owed.",
    ),
    ErrorCode.PAYOUT_ALREADY_EXISTS: (
        409,
        "errors.payout.alreadyExists",
        "A payout already exists for this round.",
    ),
    ErrorCode.RECIPIENT_NOT_ELIGIBLE: (
        409,
        "errors.payout.recipientNotEligible",
        "The recipient is not eligible for this payout.",
    ),
    ErrorCode.INSUFFICIENT_FUNDS: (
        409,
        "errors.ledger.insufficientFunds",
        "There are not enough funds for this payment method.",
    ),
    ErrorCode.COLLECTION_INCOMPLETE: (
        409,
        "errors.payout.collectionIncomplete",
        "Not all contributions have been collected.",
    ),
    ErrorCode.APPROVAL_REQUIRED: (
        409,
        "errors.approval.required",
        "This action needs approval first.",
    ),
    ErrorCode.APPROVAL_NOT_PENDING: (
        409,
        "errors.approval.notPending",
        "This approval request is no longer pending.",
    ),
    ErrorCode.PENALTY_ALREADY_PAID: (
        409,
        "errors.penalty.alreadyPaid",
        "This penalty was already paid.",
    ),
    ErrorCode.DOCUMENT_LOCKED: (
        409,
        "errors.document.locked",
        "This document is linked to a final record and cannot be removed.",
    ),
    ErrorCode.POLL_CLOSED: (409, "errors.poll.closed", "This poll is closed."),
    ErrorCode.ALREADY_VOTED_SAME: (
        409,
        "errors.poll.alreadyVotedSame",
        "You already voted for this option.",
    ),
    ErrorCode.QUORUM_NOT_MET: (409, "errors.poll.quorumNotMet", "Not enough members voted."),
    ErrorCode.RECONCILIATION_UNRESOLVED: (
        409,
        "errors.reconciliation.unresolved",
        "There is an unresolved reconciliation.",
    ),
    ErrorCode.CLOSURE_BLOCKED: (
        409,
        "errors.group.closureBlocked",
        "The group cannot be closed yet.",
    ),
    ErrorCode.MEMBER_LIMIT_REACHED: (
        409,
        "errors.membership.limitReached",
        "The group already has the maximum number of members.",
    ),
    ErrorCode.DRAW_ALREADY_DONE: (409, "errors.draw.alreadyDone", "The draw was already done."),
    ErrorCode.INVITATION_INVALID: (
        409,
        "errors.invitation.invalid",
        "This invitation is not valid.",
    ),
    ErrorCode.FILE_TOO_LARGE: (413, "errors.file.tooLarge", "The file is too large."),
    ErrorCode.FILE_TYPE_NOT_ALLOWED: (
        415,
        "errors.file.typeNotAllowed",
        "This file type is not allowed.",
    ),
    ErrorCode.VALIDATION_ERROR: (
        422,
        "errors.common.validation",
        "Some of the information is not valid.",
    ),
    ErrorCode.RULE_VIOLATION: (
        422,
        "errors.common.ruleViolation",
        "This action breaks a group rule.",
    ),
    ErrorCode.RATE_LIMITED: (
        429,
        "errors.common.rateLimited",
        "Too many requests. Please try again soon.",
    ),
    ErrorCode.INTERNAL_ERROR: (500, "errors.common.internal", "Something went wrong on our side."),
}


class ErrorDetail(BaseModel):
    field: str | None = None
    issue_key: str


class ErrorResponse(BaseModel):
    """Body of every error response. Used for OpenAPI documentation too."""

    code: str
    message_key: str
    message: str
    details: list[ErrorDetail] = Field(default_factory=list)
    request_id: str


class AppError(Exception):
    """Base class for every error the API raises on purpose."""

    def __init__(
        self,
        code: ErrorCode,
        *,
        message_key: str | None = None,
        message: str | None = None,
        details: list[ErrorDetail] | None = None,
        headers: dict[str, str] | None = None,
        status_code: int | None = None,
    ) -> None:
        default_status, default_key, default_message = _CATALOG[code]
        self.code = code
        self.status_code = status_code or default_status
        self.message_key = message_key or default_key
        self.message = message or default_message
        self.details = details or []
        self.headers = headers or {}
        super().__init__(f"{code}: {self.message}")


def get_request_id(request: Request) -> str:
    state: dict[str, Any] = request.scope.get("state", {})
    return str(state.get("request_id", "unknown"))


def _error_response(
    request: Request,
    *,
    status_code: int,
    code: ErrorCode,
    message_key: str,
    message: str,
    details: list[ErrorDetail] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    request_id = get_request_id(request)
    body = ErrorResponse(
        code=code.value,
        message_key=message_key,
        message=message,
        details=details or [],
        request_id=request_id,
    )
    # The request id header is set here too, because errors that escape the
    # middleware stack (500s) are built outside the request-id middleware.
    response_headers = {REQUEST_ID_HEADER: request_id, **(headers or {})}
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(mode="json"),
        headers=response_headers,
    )


async def app_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)
    return _error_response(
        request,
        status_code=exc.status_code,
        code=exc.code,
        message_key=exc.message_key,
        message=exc.message,
        details=exc.details,
        headers=exc.headers,
    )


def _to_camel(snake: str) -> str:
    head, *rest = snake.split("_")
    return head + "".join(part.capitalize() for part in rest)


_SKIPPED_LOCATIONS = {"body", "query", "path", "header", "cookie"}


async def validation_error_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    details: list[ErrorDetail] = []
    for error in exc.errors():
        # Only the error type and location are returned. The submitted value
        # is never echoed back: it may be a password or a payment reference.
        location = [str(part) for part in error["loc"] if str(part) not in _SKIPPED_LOCATIONS]
        details.append(
            ErrorDetail(
                field=".".join(location) or None,
                issue_key=f"errors.field.{_to_camel(str(error['type']))}",
            )
        )
    code = ErrorCode.VALIDATION_ERROR
    status_code, message_key, message = _CATALOG[code]
    return _error_response(
        request,
        status_code=status_code,
        code=code,
        message_key=message_key,
        message=message,
        details=details,
    )


# HTTP errors raised by Starlette itself (unknown path, wrong method, ...).
# TODO(plan): D03 §2 has no code for 405 or other generic 4xx errors; see Q-015
# in docs/open-questions.md. Until it is answered they use VALIDATION_ERROR.
_HTTP_STATUS_TO_CODE: dict[int, ErrorCode] = {
    401: ErrorCode.AUTH_INVALID_TOKEN,
    403: ErrorCode.AUTH_FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    429: ErrorCode.RATE_LIMITED,
}


async def http_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    if exc.status_code >= 500:
        code = ErrorCode.INTERNAL_ERROR
    else:
        code = _HTTP_STATUS_TO_CODE.get(exc.status_code, ErrorCode.VALIDATION_ERROR)
    _, message_key, message = _CATALOG[code]
    headers = dict(exc.headers) if exc.headers else None
    return _error_response(
        request,
        status_code=exc.status_code,
        code=code,
        message_key=message_key,
        message=message,
        headers=headers,
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # Full details go to the logs only (D03 §2). The client gets a generic body.
    logger.exception("Unhandled error", extra={"request_id": get_request_id(request)})
    code = ErrorCode.INTERNAL_ERROR
    status_code, message_key, message = _CATALOG[code]
    return _error_response(
        request,
        status_code=status_code,
        code=code,
        message_key=message_key,
        message=message,
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)


def error_message_keys() -> list[str]:
    """All message keys used here. Used later by the i18n completeness check."""
    return sorted(key for _, key, _ in _CATALOG.values())
