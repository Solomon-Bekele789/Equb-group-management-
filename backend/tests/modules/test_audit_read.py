"""Tests for Audit Logs read module B19 (D03 B19, D08 §2.2)."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.audit import AuditLog
from app.modules.audit.service import AuditReadService


@pytest.mark.asyncio
async def test_list_audit_logs_with_pagination() -> None:
    mock_session = AsyncMock()
    group_id = uuid.uuid4()
    now = datetime.now(UTC)

    # 3 logs
    logs = [
        AuditLog(
            id=3,
            group_id=group_id,
            action="group.activate",
            entity_type="group",
            created_at=now,
        ),
        AuditLog(
            id=2,
            group_id=group_id,
            action="member.register",
            entity_type="membership",
            created_at=now,
        ),
        AuditLog(
            id=1,
            group_id=group_id,
            action="group.create",
            entity_type="group",
            created_at=now,
        ),
    ]

    query_res = MagicMock()
    query_res.scalars.return_value.all.return_value = logs
    mock_session.execute.return_value = query_res

    service = AuditReadService(mock_session)
    page = await service.list_audit_logs(group_id=group_id, limit=2)

    assert len(page.items) == 2
    assert page.has_more is True
    assert page.next_cursor is not None
    assert page.items[0].id == 3
    assert page.items[1].id == 2
