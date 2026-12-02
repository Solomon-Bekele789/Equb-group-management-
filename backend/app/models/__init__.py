"""SQLAlchemy ORM model registry.

Importing this package ensures ``Base.metadata`` knows every table for Alembic
autogenerate and runtime FK resolution.
"""

from app.core.database import Base
from app.models.approval import ApprovalDecision, ApprovalPolicy, ApprovalRequest
from app.models.audit import AuditLog
from app.models.communication import (
    Announcement,
    AnnouncementComment,
    Meeting,
    MeetingAttendance,
    MeetingDecision,
)
from app.models.document import Document, DocumentLink
from app.models.draw import Draw
from app.models.expense import Expense, Reconciliation, ReconciliationLine
from app.models.group import Group, GroupCounter, GroupSettings, GroupSettingsHistory
from app.models.idempotency import IdempotencyKey
from app.models.ledger import LedgerCounter, LedgerEntry
from app.models.membership import Invitation, JoinRequest, Membership
from app.models.notification import Notification, NotificationDelivery
from app.models.payment import Payment, Receipt, ReceiptCounter
from app.models.payout import Payout
from app.models.penalty import Penalty
from app.models.platform import AppConfig, FeatureFlag
from app.models.poll import Poll, PollOption, RuleChange, Vote
from app.models.report import ReportJob
from app.models.round import Obligation, Round
from app.models.user import DeviceToken, NotificationPreference, User

__all__ = [
    "Announcement",
    "AnnouncementComment",
    "AppConfig",
    "ApprovalDecision",
    "ApprovalPolicy",
    "ApprovalRequest",
    "AuditLog",
    "Base",
    "DeviceToken",
    "Document",
    "DocumentLink",
    "Draw",
    "Expense",
    "FeatureFlag",
    "Group",
    "GroupCounter",
    "GroupSettings",
    "GroupSettingsHistory",
    "IdempotencyKey",
    "Invitation",
    "JoinRequest",
    "LedgerCounter",
    "LedgerEntry",
    "Meeting",
    "MeetingAttendance",
    "MeetingDecision",
    "Membership",
    "Notification",
    "NotificationDelivery",
    "NotificationPreference",
    "Obligation",
    "Payment",
    "Payout",
    "Penalty",
    "Poll",
    "PollOption",
    "Receipt",
    "ReceiptCounter",
    "Reconciliation",
    "ReconciliationLine",
    "ReportJob",
    "Round",
    "RuleChange",
    "User",
    "Vote",
]
