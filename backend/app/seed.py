"""Idempotent reference and development seed script (D06 §10, D08 §4.2).

Run with:
    python -m app.seed
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.calendar import generate_round_dates
from app.core.database import dispose_engine, get_sessionmaker
from app.models.approval import ApprovalPolicy
from app.models.group import Group, GroupCounter, GroupSettings, GroupSettingsHistory
from app.models.membership import Membership
from app.models.platform import AppConfig, FeatureFlag
from app.models.round import Obligation, Round
from app.models.user import User

DEMO_GROUP_NO = "EQ-000001"

_APPROVAL_ACTIONS = [
    "payout_approve",
    "ledger_adjustment",
    "expense_post",
    "penalty_waive",
    "payment_reverse",
    "rule_change_apply",
    "member_remove",
    "round_close_override",
    "reconciliation_accept",
    "group_close",
]

_DEMO_USERS = [
    ("11111111-1111-1111-1111-111111111101", "Abebe Bikila", "abebe@equb.local", "owner", 1),
    ("11111111-1111-1111-1111-111111111102", "Tigist Tesfaye", "tigist@equb.local", "treasurer", 2),
    ("11111111-1111-1111-1111-111111111103", "Dawit Mekonnen", "dawit@equb.local", "secretary", 3),
    ("11111111-1111-1111-1111-111111111104", "Hana Girma", "hana@equb.local", "member", 4),
    ("11111111-1111-1111-1111-111111111105", "Samuel Tadesse", "samuel@equb.local", "auditor", 5),
]


async def seed_reference_data(session: AsyncSession) -> None:
    """Seed idempotent platform reference rows (feature flags, app config)."""
    default_flags = [
        ("sms_notifications", False, {"provider": "stub"}),
        ("offline_sync", True, None),
        ("random_draw", True, None),
    ]
    for key, enabled, config in default_flags:
        existing = await session.get(FeatureFlag, key)
        if existing is None:
            session.add(FeatureFlag(key=key, enabled=enabled, config=config))

    default_configs = [
        ("min_mobile_version", {"value": "1.0.0"}),
        ("maintenance_message", {"value": ""}),
    ]
    for key, value in default_configs:
        existing_cfg = await session.get(AppConfig, key)
        if existing_cfg is None:
            session.add(AppConfig(key=key, value=value))

    counter = await session.get(GroupCounter, 1)
    if counter is None:
        session.add(GroupCounter(id=1, last_group_no=0))

    await session.flush()


async def seed_demo_group(session: AsyncSession) -> None:
    """Seed idempotent local demo group 'Mahber Equb' (D06 §10, D08 §4.2)."""
    existing_group = (
        await session.execute(select(Group).where(Group.group_no == DEMO_GROUP_NO))
    ).scalar_one_or_none()
    if existing_group is not None:
        return

    now = datetime.now(UTC)
    users_by_role: dict[str, User] = {}
    for raw_id, name, email, role, _pos in _DEMO_USERS:
        uid = uuid.UUID(raw_id)
        user = await session.get(User, uid)
        if user is None:
            user = User(id=uid, display_name=name, email=email, language="en", calendar="gregorian")
            session.add(user)
        users_by_role[role] = user

    counter = await session.get(GroupCounter, 1)
    if counter is not None and counter.last_group_no < 1:
        counter.last_group_no = 1

    owner = users_by_role["owner"]
    start_date = date.today() - timedelta(days=60)
    group = Group(
        id=uuid.UUID("22222222-2222-2222-2222-222222222201"),
        group_no=DEMO_GROUP_NO,
        name="Mahber Equb",
        description="Local development demo Equb group",
        status="active",
        currency="ETB",
        timezone="Africa/Addis_Ababa",
        contribution_amount=Decimal("1000.00"),
        frequency="monthly",
        schedule_calendar="gregorian",
        rounds_total=12,
        start_date=start_date,
        due_offset_days=3,
        grace_days=2,
        payout_method="fixed_rotation",
        created_by=owner.id,
        activated_at=now,
        version=1,
        created_at=now,
    )
    session.add(group)
    await session.flush()

    settings = GroupSettings(
        group_id=group.id,
        penalty_enabled=True,
        penalty_type="fixed",
        penalty_value=Decimal("50.00"),
        penalty_cap=Decimal("200.00"),
        allow_partial_payments=True,
        payout_requires_full_collection=True,
        updated_by=owner.id,
        updated_at=now,
    )
    session.add(settings)

    for action in _APPROVAL_ACTIONS:
        roles = ["owner"] if action in ("group_close", "member_remove") else ["owner", "treasurer"]
        session.add(
            ApprovalPolicy(
                group_id=group.id,
                action=action,
                required_count=1,
                approver_roles=roles,
            )
        )

    memberships: list[Membership] = []
    for raw_id, name, _email, role, pos in _DEMO_USERS:
        m = Membership(
            id=uuid.uuid4(),
            group_id=group.id,
            user_id=uuid.UUID(raw_id),
            member_no=pos,
            display_name=name,
            role=role,
            status="active",
            payout_position=pos,
            joined_at=now,
            version=1,
            created_at=now,
        )
        session.add(m)
        memberships.append(m)

    await session.flush()

    dates = generate_round_dates(
        start_date=start_date,
        rounds_total=12,
        frequency="monthly",
        schedule_calendar="gregorian",
        due_offset_days=3,
        grace_days=2,
    )
    for idx, (opens_on, due_on, grace_ends_on) in enumerate(dates, start=1):
        recipient = memberships[(idx - 1) % len(memberships)]
        status = "closed" if idx <= 2 else ("open" if idx == 3 else "scheduled")
        rnd = Round(
            id=uuid.uuid4(),
            group_id=group.id,
            round_no=idx,
            status=status,
            opens_on=opens_on,
            due_on=due_on,
            grace_ends_on=grace_ends_on,
            recipient_membership_id=recipient.id,
            opened_at=now if status in ("open", "closed") else None,
            closed_at=now if status == "closed" else None,
            closed_by=owner.id if status == "closed" else None,
        )
        session.add(rnd)
        await session.flush()

        if status in ("open", "closed"):
            for m_idx, m in enumerate(memberships):
                paid = Decimal("1000.00") if (status == "closed" or m_idx < 3) else Decimal("0.00")
                session.add(
                    Obligation(
                        id=uuid.uuid4(),
                        group_id=group.id,
                        round_id=rnd.id,
                        membership_id=m.id,
                        base_amount=Decimal("1000.00"),
                        penalty_amount=Decimal("0.00"),
                        verified_amount=paid,
                        status="paid" if paid >= Decimal("1000.00") else "open",
                        due_on=due_on,
                        grace_ends_on=grace_ends_on,
                        paid_at=now if paid >= Decimal("1000.00") else None,
                    )
                )

    session.add(
        GroupSettingsHistory(
            group_id=group.id,
            version=1,
            snapshot={"group": {"name": group.name, "rounds_total": 12}},
            changed_by=owner.id,
            changed_at=now,
        )
    )
    await session.flush()


async def run_seed(*, include_demo: bool = True) -> None:
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        await seed_reference_data(session)
        if include_demo:
            await seed_demo_group(session)
        await session.commit()
    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(run_seed())
