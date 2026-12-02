"""Initial database schema for Equb App (D06 §10).

Revision ID: 202610250000
Revises:
Create Date: 2026-10-25 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "202610250000"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Extensions
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto;")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
    op.execute("CREATE EXTENSION IF NOT EXISTS citext;")

    # 2. Updated_at trigger helper
    op.execute("""
        CREATE OR REPLACE FUNCTION set_updated_at()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)

    # 3. Users table
    op.create_table(
        "users",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=True),
        sa.Column("phone", sa.Text(), nullable=True),
        sa.Column("phone_verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("language", sa.String(length=2), server_default=sa.text("'en'"), nullable=False),
        sa.Column(
            "calendar", sa.String(length=10), server_default=sa.text("'gregorian'"), nullable=False
        ),
        sa.Column("avatar_document_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "is_platform_admin", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("disabled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("anonymized_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("language IN ('en', 'am')", name="ck_users_language"),
        sa.CheckConstraint("calendar IN ('gregorian', 'ethiopian')", name="ck_users_calendar"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.UniqueConstraint("phone", name="uq_users_phone"),
    )
    op.execute(
        "CREATE TRIGGER trg_users_updated_at BEFORE UPDATE ON users FOR EACH ROW EXECUTE FUNCTION set_updated_at();"
    )

    # 4. Device Tokens table
    op.create_table(
        "device_tokens",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column("token", sa.Text(), nullable=False),
        sa.Column("app_version", sa.Text(), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "platform IN ('android', 'ios', 'web')", name="ck_device_tokens_platform"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token", name="uq_device_tokens_token"),
    )
    op.create_index("ix_device_tokens_user_id", "device_tokens", ["user_id"], unique=False)

    # 5. Notification Preferences table
    op.create_table(
        "notification_preferences",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("push", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("sms", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("in_app", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.CheckConstraint(
            "category IN ('contribution_reminder', 'contribution_overdue', 'payment_update', "
            "'receipt', 'penalty', 'payout', 'draw', 'round_lifecycle', "
            "'membership', 'group_rules', 'meeting', 'announcement', "
            "'poll', 'approval', 'reconciliation', 'group_closure')",
            name="ck_notification_preferences_category",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "category"),
    )

    # 6. Group Counters table
    op.create_table(
        "group_counters",
        sa.Column("id", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("last_group_no", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute(
        "INSERT INTO group_counters (id, last_group_no) VALUES (1, 0) ON CONFLICT DO NOTHING;"
    )

    # 7. Equb Groups table
    op.create_table(
        "equb_groups",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_no", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'draft'"), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default=sa.text("'ETB'"), nullable=False),
        sa.Column(
            "timezone", sa.Text(), server_default=sa.text("'Africa/Addis_Ababa'"), nullable=False
        ),
        sa.Column("contribution_amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("frequency", sa.Text(), nullable=False),
        sa.Column("interval_days", sa.Integer(), nullable=True),
        sa.Column(
            "schedule_calendar", sa.Text(), server_default=sa.text("'gregorian'"), nullable=False
        ),
        sa.Column("rounds_total", sa.Integer(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("due_offset_days", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("grace_days", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("payout_method", sa.Text(), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("contribution_amount > 0", name="ck_groups_contribution_amount"),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'suspended', 'completed', 'archived')",
            name="ck_groups_status",
        ),
        sa.CheckConstraint(
            "frequency IN ('weekly', 'biweekly', 'monthly', 'custom_days')",
            name="ck_groups_frequency",
        ),
        sa.CheckConstraint(
            "schedule_calendar IN ('gregorian', 'ethiopian')", name="ck_groups_schedule_calendar"
        ),
        sa.CheckConstraint(
            "payout_method IN ('fixed_rotation', 'random_draw')", name="ck_groups_payout_method"
        ),
        sa.CheckConstraint("rounds_total BETWEEN 2 AND 500", name="ck_groups_rounds_total"),
        sa.CheckConstraint("due_offset_days BETWEEN 0 AND 30", name="ck_groups_due_offset_days"),
        sa.CheckConstraint("grace_days BETWEEN 0 AND 14", name="ck_groups_grace_days"),
        sa.CheckConstraint("length(name) BETWEEN 3 AND 80", name="ck_groups_name_length"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_no", name="uq_equb_groups_group_no"),
    )
    op.execute(
        "CREATE TRIGGER trg_equb_groups_updated_at BEFORE UPDATE ON equb_groups FOR EACH ROW EXECUTE FUNCTION set_updated_at();"
    )

    # 8. Group Settings table
    op.create_table(
        "group_settings",
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("penalty_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("penalty_type", sa.Text(), nullable=True),
        sa.Column("penalty_value", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("penalty_cap", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column(
            "penalty_recurring", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "allow_partial_payments", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column(
            "payout_requires_full_collection",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "payout_deduction_type", sa.Text(), server_default=sa.text("'none'"), nullable=False
        ),
        sa.Column(
            "payout_deduction_value",
            sa.Numeric(precision=14, scale=2),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "require_reconciliation_on_close",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column(
            "reminder_days",
            postgresql.ARRAY(sa.Integer()),
            server_default=sa.text("'{3,1,0}'"),
            nullable=False,
        ),
        sa.Column(
            "voting_required_for_rule_changes",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("quorum_percent", sa.Integer(), server_default=sa.text("50"), nullable=False),
        sa.Column(
            "approval_threshold_percent", sa.Integer(), server_default=sa.text("50"), nullable=False
        ),
        sa.Column(
            "allow_member_join_requests",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.Column("sms_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("quorum_percent BETWEEN 1 AND 100", name="ck_group_settings_quorum"),
        sa.CheckConstraint(
            "approval_threshold_percent BETWEEN 1 AND 100", name="ck_group_settings_threshold"
        ),
        sa.CheckConstraint(
            "payout_deduction_type IN ('none', 'fixed', 'percentage')",
            name="ck_group_settings_deduction_type",
        ),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("group_id"),
    )
    op.execute(
        "CREATE TRIGGER trg_group_settings_updated_at BEFORE UPDATE ON group_settings FOR EACH ROW EXECUTE FUNCTION set_updated_at();"
    )

    # 9. Group Settings History table
    op.create_table(
        "group_settings_history",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("changed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("rule_change_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "version", name="uq_group_settings_history_version"),
    )

    # 10. Memberships table
    op.create_table(
        "memberships",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("member_no", sa.Integer(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("phone", sa.Text(), nullable=True),
        sa.Column("role", sa.Text(), server_default=sa.text("'member'"), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("payout_position", sa.Integer(), nullable=True),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status_reason", sa.Text(), nullable=True),
        sa.Column("invited_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "role IN ('owner', 'treasurer', 'secretary', 'member', 'auditor')",
            name="ck_memberships_role",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'active', 'suspended', 'removed', 'left')",
            name="ck_memberships_status",
        ),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "member_no", name="uq_memberships_group_member_no"),
        sa.UniqueConstraint("group_id", "user_id", name="uq_memberships_group_user"),
        sa.UniqueConstraint("group_id", "payout_position", name="uq_memberships_payout_position"),
    )
    op.create_index("ix_memberships_user_id", "memberships", ["user_id"], unique=False)
    op.create_index(
        "ix_memberships_group_status", "memberships", ["group_id", "status"], unique=False
    )
    op.create_index("ix_memberships_group_role", "memberships", ["group_id", "role"], unique=False)
    op.execute(
        "CREATE TRIGGER trg_memberships_updated_at BEFORE UPDATE ON memberships FOR EACH ROW EXECUTE FUNCTION set_updated_at();"
    )

    # 11. Invitations table
    op.create_table(
        "invitations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role_on_join", sa.Text(), server_default=sa.text("'member'"), nullable=False),
        sa.Column("membership_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("max_uses", sa.Integer(), nullable=True),
        sa.Column("use_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_invitations_code"),
    )

    # 12. Join Requests table
    op.create_table(
        "join_requests",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("invitation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("decided_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'rejected')", name="ck_join_requests_status"
        ),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    # 13. Approval Policies table
    op.create_table(
        "approval_policies",
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("required_count", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("approver_roles", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.CheckConstraint(
            "action IN ('payout_approve', 'ledger_adjustment', 'expense_post', 'penalty_waive', "
            "'payment_reverse', 'rule_change_apply', 'member_remove', "
            "'round_close_override', 'reconciliation_accept', 'group_close')",
            name="ck_approval_policies_action",
        ),
        sa.CheckConstraint("required_count BETWEEN 1 AND 5", name="ck_approval_policies_count"),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("group_id", "action"),
    )

    # 13b. Contribution Rounds table
    op.create_table(
        "contribution_rounds",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("round_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'scheduled'"), nullable=False),
        sa.Column("opens_on", sa.Date(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("grace_ends_on", sa.Date(), nullable=False),
        sa.Column("recipient_membership_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("rules_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("close_override", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.CheckConstraint(
            "status IN ('scheduled', 'open', 'closed')", name="ck_contribution_rounds_status"
        ),
        sa.ForeignKeyConstraint(["closed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"]),
        sa.ForeignKeyConstraint(["recipient_membership_id"], ["memberships.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "round_no", name="uq_contribution_rounds_group_round_no"),
    )
    op.create_index(
        "ix_contribution_rounds_status_opens",
        "contribution_rounds",
        ["group_id", "status", "opens_on"],
        unique=False,
    )

    # 14. Idempotency Keys table
    op.create_table(
        "idempotency_keys",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("method", sa.Text(), nullable=True),
        sa.Column("path", sa.Text(), nullable=True),
        sa.Column("request_hash", sa.Text(), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("response_body", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("user_id", "key"),
    )
    op.create_index("ix_idempotency_keys_expires", "idempotency_keys", ["expires_at"], unique=False)

    # 15. Audit Logs table (append-only)
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("actor_role", sa.Text(), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("before", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("after", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ip", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("request_id", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_audit_logs_group_created", "audit_logs", ["group_id", "created_at"], unique=False
    )
    op.create_index(
        "ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"], unique=False
    )

    # Trigger to make audit_logs append-only
    op.execute("""
        CREATE OR REPLACE FUNCTION block_audit_log_modification()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'audit_logs entries are immutable and cannot be updated or deleted';
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_audit_logs_immutable
        BEFORE UPDATE OR DELETE ON audit_logs
        FOR EACH ROW EXECUTE FUNCTION block_audit_log_modification();
    """)

    # 16. Platform Feature Flags & App Config
    op.create_table(
        "feature_flags",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("config", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.PrimaryKeyConstraint("key"),
    )

    op.create_table(
        "app_config",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )

    # 17. Draws table
    op.create_table(
        "draws",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("executed_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("result_hash", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["executed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", name="uq_draws_group"),
    )


def downgrade() -> None:
    op.drop_table("draws")
    op.drop_table("app_config")
    op.drop_table("feature_flags")
    op.drop_index("ix_contribution_rounds_status_opens", table_name="contribution_rounds")
    op.drop_table("contribution_rounds")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_immutable ON audit_logs;")
    op.execute("DROP FUNCTION IF EXISTS block_audit_log_modification();")
    op.drop_index("ix_audit_logs_entity", table_name="audit_logs")
    op.drop_index("ix_audit_logs_group_created", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index("ix_idempotency_keys_expires", table_name="idempotency_keys")
    op.drop_table("idempotency_keys")
    op.drop_table("approval_policies")
    op.drop_table("join_requests")
    op.drop_table("invitations")
    op.execute("DROP TRIGGER IF EXISTS trg_memberships_updated_at ON memberships;")
    op.drop_index("ix_memberships_group_role", table_name="memberships")
    op.drop_index("ix_memberships_group_status", table_name="memberships")
    op.drop_index("ix_memberships_user_id", table_name="memberships")
    op.drop_table("memberships")
    op.drop_table("group_settings_history")
    op.execute("DROP TRIGGER IF EXISTS trg_group_settings_updated_at ON group_settings;")
    op.drop_table("group_settings")
    op.execute("DROP TRIGGER IF EXISTS trg_equb_groups_updated_at ON equb_groups;")
    op.drop_table("equb_groups")
    op.drop_table("group_counters")
    op.drop_table("notification_preferences")
    op.drop_index("ix_device_tokens_user_id", table_name="device_tokens")
    op.drop_table("device_tokens")
    op.execute("DROP TRIGGER IF EXISTS trg_users_updated_at ON users;")
    op.drop_table("users")
    op.execute("DROP FUNCTION IF EXISTS set_updated_at();")
