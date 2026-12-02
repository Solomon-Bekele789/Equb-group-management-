"""Stage 5 tests for B12 Notifications & Worker, B20 Sync, B21 Closure, B22 Platform Admin."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.auth import CurrentUser, get_current_user
from app.core.clock import FixedClock, get_clock
from app.core.database import get_session
from app.core.errors import AppError, ErrorCode
from app.main import create_app
from app.models.approval import ApprovalPolicy, ApprovalRequest
from app.models.communication import Announcement, Meeting
from app.models.group import Group, GroupSettings
from app.models.idempotency import IdempotencyKey
from app.models.membership import Membership
from app.models.notification import Notification, NotificationDelivery
from app.models.platform import FeatureFlag
from app.models.round import Obligation, Round
from app.models.user import DeviceToken, NotificationPreference, User
from app.modules.approvals.executors import _GroupCloseHandler
from app.modules.approvals.service import ApprovalService
from app.modules.closure.schemas import GroupCloseRequest
from app.modules.closure.service import ClosureService
from app.modules.communication.schemas import AnnouncementCreateRequest
from app.modules.communication.service import CommunicationService
from app.modules.documents.service import DocumentService
from app.modules.documents.storage import InMemoryStorageBackend
from app.modules.notifications.gateways import (
    StubSmsGateway,
    render_notification_text,
)
from app.modules.notifications.service import MAX_DELIVERY_ATTEMPTS, NotificationService
from app.modules.sync.schemas import SyncChangeItem, SyncChangesRequest
from app.modules.sync.service import SyncService
from app.worker import (
    run_cleanup_old_data,
    run_mark_overdue_notifications,
    run_send_meeting_reminders,
    run_send_reminders,
    run_verify_ledger_chain,
    run_verify_obligation_sums,
    worker_app,
)


def _res(
    scalar: object = None, *, all_rows: list[object] | None = None, first: object = None
) -> MagicMock:
    m = MagicMock()
    m.scalar_one_or_none.return_value = scalar
    m.scalar_one.return_value = scalar
    m.scalar.return_value = scalar
    m.first.return_value = first
    m.one.return_value = scalar
    m.scalars.return_value.all.return_value = all_rows or []
    m.all.return_value = all_rows or []
    return m


def _client(session: AsyncMock, user: CurrentUser, clock: FixedClock) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_clock] = lambda: clock
    return TestClient(app)


# ---------------------------------------------------------------------------
# B12 Notifications & Worker Jobs
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_b12_notifications_dedupe_preferences_and_retry_backoff() -> None:
    group_id = uuid.uuid4()
    uid = uuid.uuid4()
    now = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    clock = FixedClock(now)

    # 1. Localized template rendering strips sensitive references
    en_text = render_notification_text(
        "payment.verified",
        {"amount": "1000.00", "reference": "BANK-SECRET-999"},
        language="en",
    )
    am_text = render_notification_text(
        "payment.verified",
        {"amount": "1000.00", "reference": "BANK-SECRET-999"},
        language="am",
    )
    assert "1000.00" in en_text
    assert "BANK-SECRET-999" not in en_text
    assert "ክፍያዎ ተረጋግጧል" in am_text

    user = User(id=uid, display_name="User", phone="+251911000000", language="am")
    pref = NotificationPreference(
        user_id=uid, category="contribution_reminder", push=True, sms=True, in_app=True
    )
    gs = GroupSettings(group_id=group_id, sms_enabled=True, updated_by=uid, version=1)

    session = AsyncMock()
    added: list[object] = []
    session.add = MagicMock(side_effect=added.append)
    svc = NotificationService(session, clock)

    # Dedupe hit returns None without inserts
    session.execute.side_effect = [_res(first=(uuid.uuid4(),))]
    dup = await svc.emit(
        user_id=uid,
        group_id=group_id,
        category="contribution_reminder",
        event_type="contribution.reminder",
        template_key="contribution.reminder",
        dedupe_key="rem-1",
    )
    assert dup is None

    # Emit with group sms_enabled=True & user pref sms=True queues in_app + push + sms
    session.execute.side_effect = [_res(first=None), _res(user), _res(pref), _res(gs)]
    notif = await svc.emit(
        user_id=uid,
        group_id=group_id,
        category="contribution_reminder",
        event_type="contribution.reminder",
        template_key="contribution.reminder",
        params={"due_on": "2026-12-05"},
        dedupe_key="rem-2",
    )
    assert notif is not None
    deliveries = [o for o in added if isinstance(o, NotificationDelivery)]
    assert {d.channel for d in deliveries} == {"in_app", "push", "sms"}

    # Retry backoff up to MAX_DELIVERY_ATTEMPTS marks failed on 5th error
    push_delivery = next(d for d in deliveries if d.channel == "push")
    token = DeviceToken(id=uuid.uuid4(), user_id=uid, platform="android", token="fcm-tok-1")

    class FailingPushGateway:
        async def send_push(self, *_a: object, **_kw: object) -> str:
            raise RuntimeError("FCM timeout")

    for attempt in range(1, MAX_DELIVERY_ATTEMPTS + 1):
        push_delivery.next_attempt_at = now
        session.execute.side_effect = [
            _res(all_rows=[push_delivery]),
            _res(notif),
            _res(user),
            _res(all_rows=[token]),
        ]
        res = await svc.deliver_pending(
            push_gateway=FailingPushGateway(),
            sms_gateway=StubSmsGateway(),
        )
        assert push_delivery.attempts == attempt
        if attempt < MAX_DELIVERY_ATTEMPTS:
            assert push_delivery.status == "pending"
            assert res["failed"] == 0
        else:
            assert push_delivery.status == "failed"
            assert res["failed"] == 1


@pytest.mark.asyncio
async def test_worker_all_scheduled_tasks_registered_and_idempotent() -> None:
    expected_tasks = {
        "open_due_rounds",
        "apply_penalties",
        "send_reminders",
        "mark_overdue_notifications",
        "close_polls",
        "expire_approvals",
        "send_meeting_reminders",
        "deliver_notifications",
        "cleanup_uploads",
        "cleanup_old_data",
        "verify_ledger_chain",
        "verify_obligation_sums",
        "generate_report_job",
    }
    assert expected_tasks.issubset(set(worker_app.tasks.keys()))

    group_id = uuid.uuid4()
    uid = uuid.uuid4()
    mid = uuid.uuid4()
    now_utc = datetime(2026, 12, 5, 7, 0, tzinfo=UTC)  # 10:00 EAT (>= 09:00 Addis Ababa)
    clock = FixedClock(now_utc)

    group = Group(
        id=group_id,
        group_no="EQ-700",
        name="Worker Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("500.00"),
        frequency="monthly",
        schedule_calendar="gregorian",
        rounds_total=2,
        start_date=date(2026, 12, 1),
        due_offset_days=0,
        grace_days=1,
        payout_method="fixed_rotation",
        created_by=uid,
        version=1,
    )
    gs = GroupSettings(
        group_id=group_id, reminder_days=[3, 1, 0], sms_enabled=False, updated_by=uid, version=1
    )
    ob = Obligation(
        id=uuid.uuid4(),
        group_id=group_id,
        round_id=uuid.uuid4(),
        membership_id=mid,
        base_amount=Decimal("500.00"),
        penalty_amount=Decimal("0.00"),
        verified_amount=Decimal("500.00"),
        status="open",
        due_on=date(2026, 12, 5),
        grace_ends_on=date(2026, 12, 1),
        version=1,
    )
    rnd = Round(
        id=ob.round_id,
        group_id=group_id,
        round_no=1,
        status="open",
        opens_on=date(2026, 12, 1),
        due_on=date(2026, 12, 5),
        grace_ends_on=date(2026, 12, 6),
        recipient_membership_id=mid,
        version=1,
    )
    user = User(id=uid, display_name="Member", phone="+251911111111")

    session = AsyncMock()
    session.add = MagicMock()

    # 1. send_reminders + overdue + meeting reminders
    session.execute.side_effect = [
        _res(all_rows=[group]),
        _res(gs),
        _res(all_rows=[(ob, uid)]),
        # Reminder emit on obligation (days_left == 0):
        _res(first=None),
        _res(user),
        _res(None),
        _res(gs),
        # Upcoming payout rounds + recipients:
        _res(all_rows=[rnd]),
        _res(all_rows=[uid]),
        # Upcoming payout emit:
        _res(first=None),
        _res(user),
        _res(None),
        _res(gs),
    ]
    rem_res = await run_send_reminders(session, clock)
    assert rem_res["emitted"] == 2

    # 2. mark_overdue_notifications (due 2026-12-01 < 2026-12-05 -> week 0)
    session.execute.side_effect = [
        _res(all_rows=[group]),
        _res(all_rows=[(ob, uid)]),
        _res(first=None),
        _res(user),
        _res(None),
        _res(gs),
    ]
    overdue_res = await run_mark_overdue_notifications(session, clock)
    assert overdue_res["emitted"] == 1

    # 3. meeting reminder 30 min before start sends both 24h & 1h buckets
    mtg = Meeting(
        id=uuid.uuid4(),
        group_id=group_id,
        title="Soon",
        scheduled_at=now_utc + timedelta(minutes=30),
        status="scheduled",
        created_by=uid,
        version=1,
        created_at=now_utc,
    )
    session.execute.side_effect = [
        _res(all_rows=[mtg]),
        _res(all_rows=[uid]),
        _res(first=None),
        _res(user),
        _res(None),
        _res(gs),
        _res(first=None),
        _res(user),
        _res(None),
        _res(gs),
    ]
    mtg_rem = await run_send_meeting_reminders(session, clock)
    assert mtg_rem["emitted"] == 2

    # 4. verify_obligation_sums detects clean match & verify_ledger_chain checks empty ledger
    session.execute.side_effect = [_res(all_rows=[ob]), _res(all_rows=[(ob.id, Decimal("500.00"))])]
    ob_sum_chk = await run_verify_obligation_sums(session, clock)
    assert ob_sum_chk["mismatched_obligations"] == []

    session.execute.side_effect = [_res(all_rows=[group_id]), _res(all_rows=[])]
    chain_chk = await run_verify_ledger_chain(session, clock)
    assert chain_chk["invalid_groups"] == []

    # 5. cleanup_old_data runs all retention deletes
    del_res = MagicMock()
    del_res.rowcount = 1
    session.execute.side_effect = [
        del_res,
        del_res,
        del_res,
        del_res,
        del_res,
        _res(all_rows=[]),
    ]
    clean_res = await run_cleanup_old_data(session, clock, storage=InMemoryStorageBackend())
    assert clean_res["idempotency_keys"] == 1


# ---------------------------------------------------------------------------
# B20 Offline Mobile Sync
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_b20_sync_since_role_scoping_and_batch_changes() -> None:
    group_id = uuid.uuid4()
    member_uid = uuid.uuid4()
    now = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)

    member_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=member_uid,
        member_no=1,
        display_name="Member",
        role="member",
        status="active",
        created_at=now,
    )
    removed_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=uuid.uuid4(),
        member_no=2,
        display_name="Left",
        role="member",
        status="removed",
        left_at=now,
        created_at=now,
    )
    deleted_ann = Announcement(
        id=uuid.uuid4(),
        group_id=group_id,
        author_id=member_uid,
        title="Deleted ann",
        body="Gone",
        pinned=False,
        notify=False,
        published_at=now,
        deleted_at=now,
        created_at=now,
    )

    session = AsyncMock()
    session.add = MagicMock()
    sync_svc = SyncService(session, clock)
    member_u = CurrentUser(user_id=member_uid, display_name="Member")

    # 1. GET /sync/since includes tombstones for removed members and soft-deleted announcements
    session.execute.side_effect = [
        _res(member_m),
        _res(all_rows=[]),  # groups
        _res(all_rows=[member_m, removed_m]),  # memberships
        _res(all_rows=[]),  # rounds
        _res(all_rows=[]),  # obligations (member-scoped)
        _res(all_rows=[]),  # payments (member-scoped)
        _res(all_rows=[deleted_ann]),  # announcements
        _res(all_rows=[]),  # meetings
        _res(all_rows=[]),  # polls
        _res(all_rows=[]),  # notifications
        _res(all_rows=[]),  # deleted docs
    ]
    pulled = await sync_svc.pull_since(group_id=group_id, user=member_u)
    tomb_types = {(t.resource_type, t.id) for t in pulled.tombstones}
    assert ("membership", removed_m.id) in tomb_types
    assert ("announcement", deleted_ann.id) in tomb_types
    assert len(pulled.upserts.memberships) == 1

    # 2. POST /sync/changes handles STALE (>14d), duplicate op_id, unknown type, and isolated apply
    stale_op = uuid.uuid4()
    unknown_op = uuid.uuid4()
    dup_op = uuid.uuid4()
    ok_op = uuid.uuid4()
    notif_id = uuid.uuid4()

    notif_orm = Notification(
        id=notif_id,
        user_id=member_uid,
        group_id=group_id,
        category="general",
        type="announcement.posted",
        template_key="announcement.posted",
        params={},
        created_at=now,
    )
    dup_idem = IdempotencyKey(
        user_id=member_uid,
        key=f"sync:meeting_rsvp:{dup_op}",
        request_hash="h",
        response_status=200,
        response_body={"rsvp": "going"},
        created_at=now,
    )
    nested_cm = MagicMock()
    nested_cm.__aenter__ = AsyncMock(return_value=None)
    nested_cm.__aexit__ = AsyncMock(return_value=False)
    session.begin_nested = MagicMock(return_value=nested_cm)

    session.execute.side_effect = [
        _res(dup_idem),  # dup_op hits idempotency cache
        _res(None),  # ok_op no prior idempotency record
        _res(notif_orm),  # NotificationService.mark_read finds notif
    ]
    batch_res = await sync_svc.apply_changes(
        user=member_u,
        req=SyncChangesRequest(
            items=[
                SyncChangeItem(
                    op_id=stale_op,
                    type="notifications_read",
                    client_timestamp=now - timedelta(days=15),
                    payload={"notification_id": str(notif_id)},
                ),
                SyncChangeItem(
                    op_id=unknown_op,
                    type="hack_action",
                    client_timestamp=now,
                    payload={},
                ),
                SyncChangeItem(
                    op_id=dup_op,
                    type="meeting_rsvp",
                    client_timestamp=now,
                    payload={"meeting_id": str(uuid.uuid4()), "rsvp": "going"},
                ),
                SyncChangeItem(
                    op_id=ok_op,
                    type="notifications_read",
                    client_timestamp=now,
                    payload={"notification_id": str(notif_id)},
                ),
            ]
        ),
    )
    statuses = [r.status for r in batch_res.results]
    assert statuses == ["rejected", "rejected", "duplicate", "applied"]
    assert batch_res.results[0].error_code == "STALE"
    assert batch_res.results[1].error_code == "VALIDATION_ERROR"


# ---------------------------------------------------------------------------
# B21 Group Closure, Settlement & Archive Read-Only
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_b21_closure_check_close_executor_and_archive_readonly() -> None:
    group_id = uuid.uuid4()
    owner_uid = uuid.uuid4()
    approver_uid = uuid.uuid4()
    now = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    clock = FixedClock(now)

    group = Group(
        id=group_id,
        group_no="EQ-521",
        name="Closing Equb",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("1000.00"),
        frequency="monthly",
        schedule_calendar="gregorian",
        rounds_total=2,
        start_date=date(2026, 11, 1),
        due_offset_days=0,
        grace_days=2,
        payout_method="fixed_rotation",
        created_by=owner_uid,
        version=1,
    )
    owner_m = Membership(
        id=uuid.uuid4(),
        group_id=group_id,
        user_id=owner_uid,
        member_no=1,
        display_name="Owner",
        role="owner",
        status="active",
    )

    session = AsyncMock()
    session.add = MagicMock()
    storage = InMemoryStorageBackend()
    docs = DocumentService(session, storage, clock)
    approvals = ApprovalService(session, clock)
    closure = ClosureService(session, clock, approvals, docs)
    owner_u = CurrentUser(user_id=owner_uid, display_name="Owner")

    # 1. Failing hard check (1 open round, 1 open reconciliation) blocks closure
    session.execute.side_effect = [
        _res(owner_m),
        _res(group),
        _res(1),  # open_rounds = 1
        _res(0),  # incomplete_payouts
        _res(0),  # pending_approvals
        _res(1),  # open_recons = 1
        _res((0, Decimal("0.00"))),  # arrears
        _res(Decimal("0.00")),  # ledger balance
    ]
    chk = await closure.check_closure(group_id, owner_u)
    assert chk.can_close is False
    assert chk.can_close_with_notes is False
    assert "all_rounds_closed" in chk.failing_checks

    session.execute.side_effect = [
        _res(owner_m),
        _res(group),
        _res(1),
        _res(0),
        _res(0),
        _res(0),
        _res((0, Decimal("0.00"))),
        _res(Decimal("0.00")),
    ]
    with pytest.raises(AppError) as err_blocked:
        await closure.request_close(group_id, owner_u, GroupCloseRequest())
    assert err_blocked.value.code == ErrorCode.CLOSURE_BLOCKED

    # 2. Residual balance succeeds with residual_balance_note -> creates group_close approval
    policy = ApprovalPolicy(
        group_id=group_id, action="group_close", required_count=1, approver_roles=["owner"]
    )
    session.execute.side_effect = [
        _res(owner_m),
        _res(group),
        _res(0),  # rounds closed
        _res(0),  # payouts completed
        _res(0),  # pending approvals
        _res(0),  # open reconciliations
        _res((0, Decimal("0.00"))),
        _res(Decimal("25.00")),  # residual balance requires note
        _res(first=None),  # approvals existing pending check
        _res(policy),  # approvals create_request
        _res(all_rows=[]),  # approval decisions
        _res(all_rows=[owner_m]),  # notify members
        _res(first=None),  # notif dedupe
        _res(User(id=owner_uid, display_name="Owner", language="en")),
        _res(None),  # pref
        _res(None),  # gs
    ]
    close_req = await closure.request_close(
        group_id,
        owner_u,
        GroupCloseRequest(residual_balance_note="Donated ETB 25.00 to charity"),
    )
    assert close_req.action == "group_close"

    # 3. _GroupCloseHandler stores settlement PDF Document and completes group
    app_req = ApprovalRequest(
        id=close_req.id,
        group_id=group_id,
        action="group_close",
        subject_type="group",
        subject_id=group_id,
        payload={"residual_balance_note": "Charity"},
        payload_hash="h",
        requested_by=owner_uid,
        status="approved",
        required_count=1,
        expires_at=now + timedelta(days=7),
        created_at=now,
    )
    handler = _GroupCloseHandler()
    session.execute.side_effect = [
        _res(group),  # validate
        _res(group),  # execute_group_close Group lock
        _res(all_rows=[]),  # LedgerEntry list
    ]
    await handler.validate(session, app_req)
    out = await handler.execute(session, app_req, approver_uid, clock, None)
    assert out["status"] == "completed"
    assert group.status == "completed"

    # 4. Archived/completed group rejects new announcements via require_writable_group
    comm = CommunicationService(session, clock)
    session.execute.side_effect = [_res(owner_m), _res("archived")]
    with pytest.raises(AppError) as err_arch:
        await comm.create_announcement(
            group_id,
            owner_u,
            AnnouncementCreateRequest(title="Post after archive", body="Blocked"),
        )
    assert err_arch.value.code == ErrorCode.GROUP_NOT_ACTIVE


# ---------------------------------------------------------------------------
# B22 Platform Admin (MFA AAL2 + Zero Financial/Contact Exposure + Audited)
# ---------------------------------------------------------------------------


def test_b22_platform_admin_mfa_and_privacy_isolation() -> None:
    admin_uid = uuid.uuid4()
    target_uid = uuid.uuid4()
    group_id = uuid.uuid4()
    now = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    clock = FixedClock(now)

    session = AsyncMock()
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()

    # 1. Non-admin rejected with 403 AUTH_FORBIDDEN
    regular_u = CurrentUser(user_id=admin_uid, is_platform_admin=False, assurance_level="aal2")
    r_non_admin = _client(session, regular_u, clock).get("/api/v1/admin/stats")
    assert r_non_admin.status_code == 403
    assert r_non_admin.json()["code"] == "AUTH_FORBIDDEN"

    # 2. Platform admin at aal1 rejected with 403 MFA_REQUIRED
    aal1_admin = CurrentUser(user_id=admin_uid, is_platform_admin=True, assurance_level="aal1")
    r_aal1 = _client(session, aal1_admin, clock).get("/api/v1/admin/stats")
    assert r_aal1.status_code == 403
    assert r_aal1.json()["code"] == "MFA_REQUIRED"

    # 3. Platform admin at aal2 succeeds, writes audit logs, and leaks zero contact/financial fields
    aal2_admin = CurrentUser(user_id=admin_uid, is_platform_admin=True, assurance_level="aal2")
    client = _client(session, aal2_admin, clock)

    target_user = User(
        id=target_uid,
        display_name="Member One",
        email="secret@example.com",
        phone="+251911223344",
        language="en",
        is_platform_admin=False,
        created_at=now,
    )
    session.execute.side_effect = [_res(all_rows=[target_user])]
    r_users = client.get("/api/v1/admin/users")
    assert r_users.status_code == 200
    user_item = r_users.json()["items"][0]
    assert "email" not in user_item
    assert "phone" not in user_item

    grp_row = MagicMock()
    grp_row.id = group_id
    grp_row.group_no = "EQ-0001"
    grp_row.name = "Safe Group"
    grp_row.status = "active"
    grp_row.member_count = 12
    grp_row.created_at = now
    session.execute.side_effect = [_res(all_rows=[grp_row])]
    r_groups = client.get("/api/v1/admin/groups")
    assert r_groups.status_code == 200
    grp_item = r_groups.json()["items"][0]
    assert "contribution_amount" not in grp_item
    assert "ledger_balance" not in grp_item

    flag = FeatureFlag(key="sms_global", enabled=True, config={"provider": "stub"})
    session.execute.side_effect = [_res(flag)]
    r_flag = client.patch("/api/v1/admin/feature-flags/sms_global", json={"enabled": False})
    assert r_flag.status_code == 200
    assert r_flag.json()["enabled"] is False
    # AuditService.log appended entries to session.add across all 3 admin calls
    assert session.add.call_count >= 3
