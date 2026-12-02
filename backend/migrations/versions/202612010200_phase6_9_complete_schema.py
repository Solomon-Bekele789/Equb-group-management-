"""Phase 6-9 schema: expenses, reconciliations, reports, communication, polls, notifications, GIN.

Revision ID: 202612010200
Revises: 202612010100
Create Date: 2026-12-01 02:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "202612010200"
down_revision: str | Sequence[str] | None = "202612010100"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PHASE6_9_TABLES = [
    "expenses",
    "reconciliations",
    "reconciliation_lines",
    "report_jobs",
    "rule_changes",
    "announcements",
    "announcement_comments",
    "meetings",
    "meeting_attendance",
    "meeting_decisions",
    "polls",
    "poll_options",
    "votes",
    "notifications",
    "notification_deliveries",
]


def upgrade() -> None:
    # 1. expenses (B10b, D06 §5)
    op.create_table(
        "expenses",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=True),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("incurred_on", sa.Date(), nullable=False),
        sa.Column("payee", sa.Text(), nullable=True),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("requested_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("decided_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column("ledger_entry_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approval_request_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["decided_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["ledger_entry_id"], ["ledger_entries.id"]),
        sa.ForeignKeyConstraint(["approval_request_id"], ["approval_requests.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("amount > 0", name="ck_expenses_amount"),
        sa.CheckConstraint(
            "method IN ('cash', 'bank_transfer', 'mobile_money')",
            name="ck_expenses_method",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'posted', 'rejected', 'cancelled')",
            name="ck_expenses_status",
        ),
    )
    op.create_index("ix_expenses_group_status", "expenses", ["group_id", "status"])

    # 2. reconciliations & reconciliation_lines (B10b, D06 §5)
    op.create_table(
        "reconciliations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("as_of", sa.Date(), nullable=False),
        sa.Column("round_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("ledger_balance", sa.Numeric(14, 2), nullable=False),
        sa.Column("counted_total", sa.Numeric(14, 2), nullable=False),
        sa.Column("difference", sa.Numeric(14, 2), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'open'"), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("resolved_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolution_entry_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("approval_request_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["round_id"], ["contribution_rounds.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["resolved_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["resolution_entry_id"], ["ledger_entries.id"]),
        sa.ForeignKeyConstraint(["approval_request_id"], ["approval_requests.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('open', 'matched', 'resolved_adjusted', 'resolved_accepted')",
            name="ck_reconciliations_status",
        ),
    )
    op.create_index("ix_reconciliations_group_as_of", "reconciliations", ["group_id", "as_of"])

    op.create_table(
        "reconciliation_lines",
        sa.Column("reconciliation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("ledger_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("counted_amount", sa.Numeric(14, 2), nullable=False),
        sa.ForeignKeyConstraint(["reconciliation_id"], ["reconciliations.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("reconciliation_id", "method"),
        sa.CheckConstraint(
            "method IN ('cash', 'bank_transfer', 'mobile_money')",
            name="ck_reconciliation_lines_method",
        ),
    )

    # 3. report_jobs (B16, D06 §6)
    op.create_table(
        "report_jobs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("requested_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column(
            "params",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("format", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'queued'"), nullable=False),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("format IN ('json', 'pdf', 'xlsx')", name="ck_report_jobs_format"),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'failed')",
            name="ck_report_jobs_status",
        ),
    )
    op.create_index("ix_report_jobs_group_created", "report_jobs", ["group_id", "created_at"])

    # 4. rule_changes (B14, D06 §6)
    op.create_table(
        "rule_changes",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("poll_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("proposed_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("changes", postgresql.JSONB(), nullable=False),
        sa.Column(
            "status",
            sa.Text(),
            server_default=sa.text("'pending_application'"),
            nullable=False,
        ),
        sa.Column("effective_from_round_no", sa.Integer(), nullable=True),
        sa.Column("applied_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["proposed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["applied_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('pending_application', 'applied', 'cancelled')",
            name="ck_rule_changes_status",
        ),
    )

    # 5. announcements, announcement_comments, meetings, attendance, decisions (B13)
    op.create_table(
        "announcements",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("author_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("pinned", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("notify", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "published_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("length(title) BETWEEN 3 AND 120", name="ck_announcements_title_len"),
    )
    op.create_index(
        "ix_announcements_group_published", "announcements", ["group_id", "published_at"]
    )
    op.execute(
        "CREATE TRIGGER trg_announcements_updated_at "
        "BEFORE UPDATE ON announcements FOR EACH ROW EXECUTE FUNCTION set_updated_at();"
    )

    op.create_table(
        "announcement_comments",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("announcement_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("author_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("hidden_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["announcement_id"], ["announcements.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["hidden_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_announcement_comments_ann_id", "announcement_comments", ["announcement_id"])

    op.create_table(
        "meetings",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("agenda", sa.Text(), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_min", sa.Integer(), nullable=True),
        sa.Column("location", sa.Text(), nullable=True),
        sa.Column("online_url", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'scheduled'"), nullable=False),
        sa.Column("minutes", sa.Text(), nullable=True),
        sa.Column("minutes_updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["minutes_updated_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('scheduled', 'held', 'cancelled')", name="ck_meetings_status"
        ),
        sa.CheckConstraint("length(title) BETWEEN 3 AND 120", name="ck_meetings_title_len"),
    )
    op.create_index("ix_meetings_group_scheduled", "meetings", ["group_id", "scheduled_at"])
    op.execute(
        "CREATE TRIGGER trg_meetings_updated_at "
        "BEFORE UPDATE ON meetings FOR EACH ROW EXECUTE FUNCTION set_updated_at();"
    )

    op.create_table(
        "meeting_attendance",
        sa.Column("meeting_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("membership_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("rsvp", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=True),
        sa.Column("recorded_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["meeting_id"], ["meetings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["membership_id"], ["memberships.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["recorded_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("meeting_id", "membership_id"),
        sa.CheckConstraint(
            "rsvp IS NULL OR rsvp IN ('going', 'maybe', 'declined')",
            name="ck_meeting_attendance_rsvp",
        ),
        sa.CheckConstraint(
            "status IS NULL OR status IN ('present', 'absent', 'excused')",
            name="ck_meeting_attendance_status",
        ),
    )
    op.execute(
        "CREATE TRIGGER trg_meeting_attendance_updated_at "
        "BEFORE UPDATE ON meeting_attendance FOR EACH ROW EXECUTE FUNCTION set_updated_at();"
    )

    op.create_table(
        "meeting_decisions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("meeting_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("poll_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["meeting_id"], ["meetings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )

    # 6. polls, poll_options, votes (B14, D06 §6)
    op.create_table(
        "polls",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'open'"), nullable=False),
        sa.Column("opens_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closes_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("quorum_percent", sa.Integer(), nullable=False),
        sa.Column("threshold_percent", sa.Integer(), nullable=False),
        sa.Column("eligible_count", sa.Integer(), nullable=False),
        sa.Column("rule_change_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("proposed_changes", postgresql.JSONB(), nullable=True),
        sa.Column("result", postgresql.JSONB(), nullable=True),
        sa.Column("result_reason", sa.Text(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["rule_change_id"], ["rule_changes.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("kind IN ('poll', 'proposal')", name="ck_polls_kind"),
        sa.CheckConstraint(
            "status IN ('open', 'passed', 'rejected', 'cancelled')",
            name="ck_polls_status",
        ),
        sa.CheckConstraint("quorum_percent BETWEEN 1 AND 100", name="ck_polls_quorum"),
        sa.CheckConstraint("threshold_percent BETWEEN 1 AND 100", name="ck_polls_threshold"),
    )
    op.create_index("ix_polls_group_status_closes", "polls", ["group_id", "status", "closes_at"])

    op.create_table(
        "poll_options",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("poll_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["poll_id"], ["polls.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("poll_id", "sort", name="uq_poll_options_poll_sort"),
    )

    op.create_table(
        "votes",
        sa.Column("poll_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("membership_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("choice", sa.Text(), nullable=True),
        sa.Column("option_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("cast_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["poll_id"], ["polls.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["membership_id"], ["memberships.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["option_id"], ["poll_options.id"]),
        sa.PrimaryKeyConstraint("poll_id", "membership_id"),
        sa.CheckConstraint(
            "choice IS NULL OR choice IN ('yes', 'no', 'abstain')",
            name="ck_votes_choice",
        ),
    )

    # 7. notifications & notification_deliveries (B12, D06 §6)
    op.create_table(
        "notifications",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("template_key", sa.Text(), nullable=False),
        sa.Column(
            "params",
            postgresql.JSONB(),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("dedupe_key", sa.Text(), nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_notifications_user_dedupe",
        "notifications",
        ["user_id", "dedupe_key"],
        unique=True,
        postgresql_where=sa.text("dedupe_key IS NOT NULL"),
    )
    op.create_index("ix_notifications_user_created", "notifications", ["user_id", "created_at"])
    op.create_index("ix_notifications_user_read", "notifications", ["user_id", "read_at"])

    op.create_table(
        "notification_deliveries",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("notification_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("channel", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("provider_ref", sa.Text(), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["notification_id"], ["notifications.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "channel IN ('in_app', 'push', 'sms')",
            name="ck_notification_deliveries_channel",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'sent', 'failed', 'skipped')",
            name="ck_notification_deliveries_status",
        ),
    )
    op.create_index(
        "ix_notification_deliveries_status_next",
        "notification_deliveries",
        ["status", "next_attempt_at"],
    )

    # 8. pg_trgm search GIN indexes (D06 §9, B17)
    op.execute(
        "CREATE INDEX ix_payments_reference_trgm ON payments USING gin (reference gin_trgm_ops);"
    )
    op.execute(
        "CREATE INDEX ix_ledger_entries_reference_trgm "
        "ON ledger_entries USING gin (reference gin_trgm_ops);"
    )
    op.execute(
        "CREATE INDEX ix_documents_original_name_trgm "
        "ON documents USING gin (original_name gin_trgm_ops);"
    )
    op.execute(
        "CREATE INDEX ix_announcements_title_trgm ON announcements USING gin (title gin_trgm_ops);"
    )
    op.execute("CREATE INDEX ix_meetings_title_trgm ON meetings USING gin (title gin_trgm_ops);")
    op.execute("CREATE INDEX ix_polls_title_trgm ON polls USING gin (title gin_trgm_ops);")

    # 9. Enable RLS on all 15 new tables
    for table in _PHASE6_9_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")


def downgrade() -> None:
    for table in reversed(_PHASE6_9_TABLES):
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")

    op.execute("DROP INDEX IF EXISTS ix_polls_title_trgm;")
    op.execute("DROP INDEX IF EXISTS ix_meetings_title_trgm;")
    op.execute("DROP INDEX IF EXISTS ix_announcements_title_trgm;")
    op.execute("DROP INDEX IF EXISTS ix_documents_original_name_trgm;")
    op.execute("DROP INDEX IF EXISTS ix_ledger_entries_reference_trgm;")
    op.execute("DROP INDEX IF EXISTS ix_payments_reference_trgm;")

    op.drop_index("ix_notification_deliveries_status_next", table_name="notification_deliveries")
    op.drop_table("notification_deliveries")
    op.drop_index("ix_notifications_user_read", table_name="notifications")
    op.drop_index("ix_notifications_user_created", table_name="notifications")
    op.drop_index("uq_notifications_user_dedupe", table_name="notifications")
    op.drop_table("notifications")

    op.drop_table("votes")
    op.drop_table("poll_options")
    op.drop_index("ix_polls_group_status_closes", table_name="polls")
    op.drop_table("polls")

    op.drop_table("meeting_decisions")
    op.execute("DROP TRIGGER IF EXISTS trg_meeting_attendance_updated_at ON meeting_attendance;")
    op.drop_table("meeting_attendance")
    op.execute("DROP TRIGGER IF EXISTS trg_meetings_updated_at ON meetings;")
    op.drop_index("ix_meetings_group_scheduled", table_name="meetings")
    op.drop_table("meetings")

    op.drop_index("ix_announcement_comments_ann_id", table_name="announcement_comments")
    op.drop_table("announcement_comments")
    op.execute("DROP TRIGGER IF EXISTS trg_announcements_updated_at ON announcements;")
    op.drop_index("ix_announcements_group_published", table_name="announcements")
    op.drop_table("announcements")

    op.drop_table("rule_changes")
    op.drop_index("ix_report_jobs_group_created", table_name="report_jobs")
    op.drop_table("report_jobs")
    op.drop_table("reconciliation_lines")
    op.drop_index("ix_reconciliations_group_as_of", table_name="reconciliations")
    op.drop_table("reconciliations")
    op.drop_index("ix_expenses_group_status", table_name="expenses")
    op.drop_table("expenses")
