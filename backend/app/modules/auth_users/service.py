"""Service layer for Auth and Users module B02 (D03 B02, D06 §13)."""

from datetime import UTC, datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import AuditService
from app.core.auth import CurrentUser
from app.core.errors import AppError, ErrorCode
from app.models.document import Document
from app.models.group import Group
from app.models.membership import Membership
from app.models.user import DeviceToken, NotificationPreference, User
from app.modules.auth_users.schemas import (
    DeviceRegisterRequest,
    DeviceResponse,
    NotificationPreferenceItem,
    NotificationPreferencesResponse,
    NotificationPreferencesUpdateRequest,
    UserExportData,
    UserGroupMembershipResponse,
    UserResponse,
    UserUpdateRequest,
)
from app.modules.documents.storage import AVATARS_BUCKET, StorageBackend, get_storage_backend

ALL_CATEGORIES = [
    "contribution_reminder",
    "contribution_overdue",
    "payment_update",
    "receipt",
    "penalty",
    "payout",
    "draw",
    "round_lifecycle",
    "membership",
    "group_rules",
    "meeting",
    "announcement",
    "poll",
    "approval",
    "reconciliation",
    "group_closure",
]


class UserService:
    def __init__(
        self,
        session: AsyncSession,
        audit: AuditService | None = None,
        storage: StorageBackend | None = None,
    ) -> None:
        self.session = session
        self.audit = audit
        self.storage = storage

    async def _to_user_response(self, user: User) -> UserResponse:
        avatar_url: str | None = None
        if user.avatar_document_id is not None:
            doc = (
                await self.session.execute(
                    select(Document).where(
                        Document.id == user.avatar_document_id,
                        Document.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
            if doc is not None:
                backend = self.storage or get_storage_backend()
                avatar_url = await backend.create_signed_url(
                    AVATARS_BUCKET, doc.storage_path, expires_in=60
                )
        return UserResponse(
            id=user.id,
            display_name=user.display_name,
            email=user.email,
            phone=user.phone,
            phone_verified=user.phone_verified,
            language=user.language,
            calendar=user.calendar,
            avatar_url=avatar_url,
            is_platform_admin=bool(user.is_platform_admin),
            created_at=user.created_at,
        )

    async def get_me(self, current_user: CurrentUser) -> UserResponse:
        result = await self.session.execute(select(User).where(User.id == current_user.user_id))
        user = result.scalar_one_or_none()
        if user is None:
            raise AppError(ErrorCode.NOT_FOUND)
        return await self._to_user_response(user)

    async def update_me(self, current_user: CurrentUser, req: UserUpdateRequest) -> UserResponse:
        result = await self.session.execute(select(User).where(User.id == current_user.user_id))
        user = result.scalar_one_or_none()
        if user is None:
            raise AppError(ErrorCode.NOT_FOUND)

        before = {
            "display_name": user.display_name,
            "phone": user.phone,
            "language": user.language,
            "calendar": user.calendar,
        }

        if req.display_name is not None:
            user.display_name = req.display_name
        if req.language is not None:
            user.language = req.language
        if req.calendar is not None:
            user.calendar = req.calendar
        if req.phone is not None and req.phone != user.phone:
            # Check unique phone
            existing_phone = await self.session.execute(
                select(User).where(User.phone == req.phone, User.id != user.id)
            )
            if existing_phone.scalar_one_or_none() is not None:
                raise AppError(ErrorCode.CONFLICT, message="Phone number is already in use")
            user.phone = req.phone
            user.phone_verified = False  # requires re-verification (D03 B02)

        after = {
            "display_name": user.display_name,
            "phone": user.phone,
            "language": user.language,
            "calendar": user.calendar,
        }

        if self.audit:
            await self.audit.log(
                action="user.update_profile",
                entity_type="user",
                entity_id=user.id,
                actor_user_id=user.id,
                before=before,
                after=after,
            )

        await self.session.flush()
        return await self._to_user_response(user)

    async def get_my_groups(self, current_user: CurrentUser) -> list[UserGroupMembershipResponse]:
        query = (
            select(Membership, Group)
            .join(Group, Membership.group_id == Group.id)
            .where(Membership.user_id == current_user.user_id)
            .order_by(Membership.created_at.desc())
        )
        result = await self.session.execute(query)
        rows = result.all()

        return [
            UserGroupMembershipResponse(
                group_id=group.id,
                group_no=group.group_no,
                group_name=group.name,
                role=membership.role,
                status=membership.status,
                member_no=membership.member_no,
                payout_position=membership.payout_position,
            )
            for membership, group in rows
        ]

    async def register_device(
        self, current_user: CurrentUser, req: DeviceRegisterRequest
    ) -> DeviceResponse:
        now = datetime.now(UTC)
        result = await self.session.execute(
            select(DeviceToken).where(DeviceToken.token == req.token)
        )
        existing = result.scalar_one_or_none()

        if existing is not None:
            # Token re-assigned to current user if signed in on same device (D03 B02)
            existing.user_id = current_user.user_id
            existing.platform = req.platform
            existing.app_version = req.app_version
            existing.last_seen_at = now
            existing.revoked_at = None
            device = existing
        else:
            device = DeviceToken(
                user_id=current_user.user_id,
                platform=req.platform,
                token=req.token,
                app_version=req.app_version,
                last_seen_at=now,
            )
            self.session.add(device)

        await self.session.flush()
        return DeviceResponse(
            id=device.id,
            platform=device.platform,
            token=device.token,
            app_version=device.app_version,
            last_seen_at=device.last_seen_at,
            created_at=device.created_at,
        )

    async def revoke_device(self, current_user: CurrentUser, token: str) -> None:
        now = datetime.now(UTC)
        result = await self.session.execute(
            select(DeviceToken).where(
                DeviceToken.token == token,
                DeviceToken.user_id == current_user.user_id,
            )
        )
        device = result.scalar_one_or_none()
        if device is not None:
            device.revoked_at = now
            await self.session.flush()

    async def get_notification_preferences(
        self, current_user: CurrentUser
    ) -> NotificationPreferencesResponse:
        result = await self.session.execute(
            select(NotificationPreference).where(
                NotificationPreference.user_id == current_user.user_id
            )
        )
        prefs_map = {p.category: p for p in result.scalars().all()}

        items: list[NotificationPreferenceItem] = []
        for cat in ALL_CATEGORIES:
            if cat in prefs_map:
                p = prefs_map[cat]
                items.append(
                    NotificationPreferenceItem(
                        category=cat,
                        push=p.push,
                        sms=p.sms,
                        in_app=p.in_app,
                    )
                )
            else:
                items.append(
                    NotificationPreferenceItem(
                        category=cat,
                        push=True,
                        sms=False,
                        in_app=True,
                    )
                )
        return NotificationPreferencesResponse(preferences=items)

    async def update_notification_preferences(
        self, current_user: CurrentUser, req: NotificationPreferencesUpdateRequest
    ) -> NotificationPreferencesResponse:
        for item in req.preferences:
            if item.category not in ALL_CATEGORIES:
                continue
            result = await self.session.execute(
                select(NotificationPreference).where(
                    NotificationPreference.user_id == current_user.user_id,
                    NotificationPreference.category == item.category,
                )
            )
            pref = result.scalar_one_or_none()
            if pref is not None:
                pref.push = item.push
                pref.sms = item.sms
                pref.in_app = item.in_app
            else:
                pref = NotificationPreference(
                    user_id=current_user.user_id,
                    category=item.category,
                    push=item.push,
                    sms=item.sms,
                    in_app=item.in_app,
                )
                self.session.add(pref)

        await self.session.flush()
        return await self.get_notification_preferences(current_user)

    async def export_user_data(self, current_user: CurrentUser) -> UserExportData:
        profile = await self.get_me(current_user)
        memberships = await self.get_my_groups(current_user)
        devices_result = await self.session.execute(
            select(DeviceToken).where(
                DeviceToken.user_id == current_user.user_id,
                DeviceToken.revoked_at.is_(None),
            )
        )
        devices = [
            DeviceResponse(
                id=d.id,
                platform=d.platform,
                token=d.token,
                app_version=d.app_version,
                last_seen_at=d.last_seen_at,
                created_at=d.created_at,
            )
            for d in devices_result.scalars().all()
        ]
        prefs = await self.get_notification_preferences(current_user)

        return UserExportData(
            profile=profile,
            memberships=memberships,
            devices=devices,
            notification_preferences=prefs.preferences,
            exported_at=datetime.now(UTC),
        )

    async def delete_account(self, current_user: CurrentUser) -> None:
        """Anonymize account per D06 §13, blocking if sole owner of active group."""
        # 1. Check if caller is sole active owner of any active group
        # Find active groups where user is an owner
        owner_memberships = await self.session.execute(
            select(Membership.group_id)
            .join(Group, Membership.group_id == Group.id)
            .where(
                Membership.user_id == current_user.user_id,
                Membership.role == "owner",
                Membership.status == "active",
                Group.status == "active",
            )
        )
        active_group_ids = owner_memberships.scalars().all()

        for gid in active_group_ids:
            # Count other active owners in this group
            other_owners_count = await self.session.execute(
                select(func.count(Membership.id)).where(
                    Membership.group_id == gid,
                    Membership.role == "owner",
                    Membership.status == "active",
                    Membership.user_id != current_user.user_id,
                )
            )
            if (other_owners_count.scalar() or 0) == 0:
                raise AppError(
                    ErrorCode.RULE_VIOLATION,
                    message=(
                        "You cannot delete your account while you are the sole owner "
                        "of an active group."
                    ),
                )

        # 2. Anonymize user
        result = await self.session.execute(select(User).where(User.id == current_user.user_id))
        user = result.scalar_one_or_none()
        if user is None:
            raise AppError(ErrorCode.NOT_FOUND)

        now = datetime.now(UTC)
        user.display_name = "Deleted User"
        user.email = None
        user.phone = None
        user.phone_verified = False
        user.avatar_document_id = None
        user.disabled_at = now
        user.anonymized_at = now

        # Revoke device tokens
        await self.session.execute(
            delete(DeviceToken).where(DeviceToken.user_id == current_user.user_id)
        )

        if self.audit:
            await self.audit.log(
                action="user.delete_account",
                entity_type="user",
                entity_id=user.id,
                actor_user_id=user.id,
            )

        await self.session.flush()
