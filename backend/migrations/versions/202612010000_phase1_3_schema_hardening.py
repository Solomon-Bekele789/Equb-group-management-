"""Phase 1-3 schema hardening: deferrable constraints, RLS, citext, partial indexes (D06).

Revision ID: 202612010000
Revises: 202610260000
Create Date: 2026-12-01 00:00:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "202612010000"
down_revision: str | Sequence[str] | None = "202610260000"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ALL_TABLES = [
    "users",
    "device_tokens",
    "notification_preferences",
    "idempotency_keys",
    "group_counters",
    "equb_groups",
    "group_settings",
    "group_settings_history",
    "approval_policies",
    "memberships",
    "invitations",
    "join_requests",
    "draws",
    "contribution_rounds",
    "contribution_obligations",
    "audit_logs",
    "feature_flags",
    "app_config",
]


def upgrade() -> None:
    # 1. Make payout_position unique constraint deferrable so position swaps work cleanly
    op.drop_constraint("uq_memberships_payout_position", "memberships", type_="unique")
    op.create_unique_constraint(
        "uq_memberships_payout_position",
        "memberships",
        ["group_id", "payout_position"],
        deferrable=True,
        initially="DEFERRED",
    )

    # 2. One pending join request per user per group (D06 §4)
    op.execute(
        "CREATE UNIQUE INDEX uq_join_requests_pending "
        "ON join_requests (group_id, user_id) WHERE status = 'pending';"
    )

    # 3. Enforce interval_days presence only for custom_days (D06 §4)
    op.create_check_constraint(
        "ck_groups_interval_days",
        "equb_groups",
        "(frequency = 'custom_days' AND interval_days BETWEEN 1 AND 365) "
        "OR (frequency <> 'custom_days' AND interval_days IS NULL)",
    )

    # 4. Case-insensitive email column via citext (D06 §3)
    op.execute("ALTER TABLE users ALTER COLUMN email TYPE citext;")

    # 5. Trigram GIN index on memberships.display_name (D06 §9)
    op.execute(
        "CREATE INDEX ix_memberships_display_name_trgm "
        "ON memberships USING gin (display_name gin_trgm_ops);"
    )

    # 6. Enable RLS deny-all default on every table (D06 §1, ADR-002)
    for table in _ALL_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")


def downgrade() -> None:
    for table in reversed(_ALL_TABLES):
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")

    op.execute("DROP INDEX IF EXISTS ix_memberships_display_name_trgm;")
    op.execute("ALTER TABLE users ALTER COLUMN email TYPE text;")
    op.drop_constraint("ck_groups_interval_days", "equb_groups", type_="check")
    op.execute("DROP INDEX IF EXISTS uq_join_requests_pending;")

    op.drop_constraint("uq_memberships_payout_position", "memberships", type_="unique")
    op.create_unique_constraint(
        "uq_memberships_payout_position",
        "memberships",
        ["group_id", "payout_position"],
    )
