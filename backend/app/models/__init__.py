"""SQLAlchemy ORM models.

Import every model here so ``Base.metadata`` knows about all tables when
Alembic runs ``--autogenerate``.
"""

from app.core.database import Base
from app.models.approval import ApprovalPolicy
from app.models.audit import AuditLog
from app.models.document import Document, DocumentLink
from app.models.draw import Draw
from app.models.group import Group, GroupCounter, GroupSettings, GroupSettingsHistory
from app.models.idempotency import IdempotencyKey
from app.models.ledger import LedgerCounter, LedgerEntry
from app.models.membership import Invitation, JoinRequest, Membership
from app.models.payment import Payment, Receipt, ReceiptCounter
from app.models.platform import AppConfig, FeatureFlag
from app.models.round import Obligation, Round
from app.models.user import DeviceToken, NotificationPreference, User

__all__ = [
    "AppConfig",
    "ApprovalPolicy",
    "AuditLog",
    "Base",
    "DeviceToken",
    "Document",
    "DocumentLink",
    "Draw",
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
    "Membership",
    "NotificationPreference",
    "Obligation",
    "Payment",
    "Receipt",
    "ReceiptCounter",
    "Round",
    "User",
]
