"""Phase 4-5 schema: documents, ledger, payments, receipts, approvals, penalties, payouts.

Revision ID: 202612010100
Revises: 202612010000
Create Date: 2026-12-01 01:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "202612010100"
down_revision: str | Sequence[str] | None = "202612010000"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PHASE4_5_TABLES = [
    "documents",
    "document_links",
    "ledger_counters",
    "ledger_entries",
    "payments",
    "receipt_counters",
    "receipts",
    "approval_requests",
    "approval_decisions",
    "penalties",
    "payouts",
]

_DOCUMENT_KINDS = (
    "'payment_evidence', 'payout_evidence', 'expense_evidence', "
    "'meeting_minutes', 'group_agreement', 'receipt_pdf', 'report', 'avatar'"
)
_LEDGER_TYPES = (
    "'opening_balance', 'contribution', 'penalty', 'payout', "
    "'fee', 'expense', 'adjustment', 'reversal'"
)
_APPROVAL_ACTIONS = (
    "'payout_approve', 'ledger_adjustment', 'expense_post', 'penalty_waive', "
    "'payment_reverse', 'rule_change_apply', 'member_remove', "
    "'round_close_override', 'reconciliation_accept', 'group_close'"
)
_APPROVAL_STATUSES = "'pending', 'approved', 'rejected', 'expired', 'cancelled'"


def upgrade() -> None:
    # 1. documents & document_links (B15, D06 §6)
    op.create_table(
        "documents",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("original_name", sa.Text(), nullable=True),
        sa.Column("mime", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_path", name="uq_documents_storage_path"),
        sa.CheckConstraint(f"kind IN ({_DOCUMENT_KINDS})", name="ck_documents_kind"),
        sa.CheckConstraint("size_bytes > 0", name="ck_documents_size_bytes"),
    )
    op.create_index("ix_documents_group_kind", "documents", ["group_id", "kind"])

    op.create_table(
        "document_links",
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("document_id", "entity_type", "entity_id"),
    )
    op.create_index("ix_document_links_entity", "document_links", ["entity_type", "entity_id"])

    # 2. ledger_counters & ledger_entries (B10, D06 §5)
    op.create_table(
        "ledger_counters",
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "last_entry_no",
            sa.BigInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("last_hash", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("group_id"),
    )

    op.create_table(
        "ledger_entries",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entry_no", sa.BigInteger(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("direction", sa.Text(), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("round_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("membership_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("payment_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("payout_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("expense_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("penalty_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reverses_entry_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reference", sa.Text(), nullable=True),
        sa.Column("memo", sa.Text(), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("prev_hash", sa.Text(), nullable=False),
        sa.Column("entry_hash", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["round_id"], ["contribution_rounds.id"]),
        sa.ForeignKeyConstraint(["membership_id"], ["memberships.id"]),
        sa.ForeignKeyConstraint(["reverses_entry_id"], ["ledger_entries.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "entry_no", name="uq_ledger_entries_group_entry_no"),
        sa.CheckConstraint(f"type IN ({_LEDGER_TYPES})", name="ck_ledger_entries_type"),
        sa.CheckConstraint("direction IN ('in', 'out')", name="ck_ledger_entries_direction"),
        sa.CheckConstraint("amount > 0", name="ck_ledger_entries_amount"),
        sa.CheckConstraint(
            "method IN ('cash', 'bank_transfer', 'mobile_money')",
            name="ck_ledger_entries_method",
        ),
    )
    op.create_index(
        "uq_ledger_entries_reverses",
        "ledger_entries",
        ["reverses_entry_id"],
        unique=True,
        postgresql_where=sa.text("reverses_entry_id IS NOT NULL"),
    )
    op.create_index(
        "ix_ledger_entries_group_occurred", "ledger_entries", ["group_id", "occurred_on"]
    )
    op.create_index(
        "ix_ledger_entries_group_type_occurred",
        "ledger_entries",
        ["group_id", "type", "occurred_on"],
    )
    op.create_index("ix_ledger_entries_group_round", "ledger_entries", ["group_id", "round_id"])
    op.create_index("ix_ledger_entries_payment_id", "ledger_entries", ["payment_id"])
    op.create_index("ix_ledger_entries_payout_id", "ledger_entries", ["payout_id"])

    op.execute(
        """
        CREATE OR REPLACE FUNCTION block_ledger_entry_modification()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'ledger_entries is strictly append-only';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_ledger_entries_immutable
        BEFORE UPDATE OR DELETE ON ledger_entries
        FOR EACH ROW EXECUTE FUNCTION block_ledger_entry_modification();
        """
    )

    # 3. payments, receipt_counters, receipts (B07, D06 §5)
    op.create_table(
        "payments",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("obligation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("membership_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column(
            "principal_amount",
            sa.Numeric(14, 2),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "penalty_amount",
            sa.Numeric(14, 2),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column("reference", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'submitted'"), nullable=False),
        sa.Column("submitted_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "recorded_for_member",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("verified_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("reversed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["obligation_id"], ["contribution_obligations.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["membership_id"], ["memberships.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["verified_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["rejected_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("amount > 0", name="ck_payments_amount"),
        sa.CheckConstraint(
            "method IN ('cash', 'bank_transfer', 'mobile_money')",
            name="ck_payments_method",
        ),
        sa.CheckConstraint(
            "status IN ('submitted', 'verified', 'rejected', 'reversed')",
            name="ck_payments_status",
        ),
        sa.CheckConstraint(
            "status <> 'verified' OR (principal_amount + penalty_amount = amount)",
            name="ck_payments_verified_allocation",
        ),
        sa.CheckConstraint(
            "method = 'cash' OR (reference IS NOT NULL AND length(reference) >= 3)",
            name="ck_payments_non_cash_reference",
        ),
    )
    op.create_index("ix_payments_obligation_id", "payments", ["obligation_id"])
    op.create_index(
        "ix_payments_group_status_created", "payments", ["group_id", "status", "created_at"]
    )
    op.create_index(
        "ix_payments_group_membership_created",
        "payments",
        ["group_id", "membership_id", "created_at"],
    )
    op.create_index(
        "uq_payments_group_method_reference",
        "payments",
        ["group_id", "method", "reference"],
        unique=True,
        postgresql_where=sa.text("reference IS NOT NULL AND status IN ('submitted', 'verified')"),
    )
    op.execute(
        "CREATE TRIGGER trg_payments_updated_at "
        "BEFORE UPDATE ON payments FOR EACH ROW EXECUTE FUNCTION set_updated_at();"
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION block_verified_payment_modification()
        RETURNS TRIGGER AS $$
        BEGIN
            IF TG_OP = 'DELETE' THEN
                IF OLD.status IN ('verified', 'reversed') THEN
                    RAISE EXCEPTION 'Verified or reversed payments cannot be deleted';
                END IF;
                RETURN OLD;
            END IF;
            IF OLD.status = 'reversed' THEN
                RAISE EXCEPTION 'Reversed payments are immutable';
            END IF;
            IF OLD.status = 'verified' THEN
                IF NEW.status <> 'reversed'
                    OR NEW.amount <> OLD.amount
                    OR NEW.principal_amount <> OLD.principal_amount
                    OR NEW.penalty_amount <> OLD.penalty_amount
                    OR NEW.method <> OLD.method
                    OR NEW.paid_on <> OLD.paid_on
                    OR NEW.reference IS DISTINCT FROM OLD.reference
                    OR NEW.obligation_id <> OLD.obligation_id
                    OR NEW.membership_id <> OLD.membership_id THEN
                    RAISE EXCEPTION 'Verified payment financial fields cannot be modified';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_payments_verified_immutable
        BEFORE UPDATE OR DELETE ON payments
        FOR EACH ROW EXECUTE FUNCTION block_verified_payment_modification();
        """
    )

    op.create_table(
        "receipt_counters",
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("last_no", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("group_id"),
    )

    op.create_table(
        "receipts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("payment_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("receipt_no", sa.Text(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("issued_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["issued_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("payment_id", name="uq_receipts_payment"),
        sa.UniqueConstraint("group_id", "receipt_no", name="uq_receipts_group_no"),
    )

    # 4. approval_requests & approval_decisions (B11, D06 §6)
    op.create_table(
        "approval_requests",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("subject_type", sa.Text(), nullable=False),
        sa.Column("subject_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.Column("payload_hash", sa.Text(), nullable=False),
        sa.Column("requested_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("required_count", sa.Integer(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("result", postgresql.JSONB(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(f"action IN ({_APPROVAL_ACTIONS})", name="ck_approval_requests_action"),
        sa.CheckConstraint(f"status IN ({_APPROVAL_STATUSES})", name="ck_approval_requests_status"),
        sa.CheckConstraint("required_count BETWEEN 1 AND 5", name="ck_approval_requests_count"),
    )
    op.create_index(
        "ix_approval_requests_group_status", "approval_requests", ["group_id", "status"]
    )
    op.create_index(
        "ix_approval_requests_subject", "approval_requests", ["subject_type", "subject_id"]
    )

    op.create_table(
        "approval_decisions",
        sa.Column("request_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("decider_user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["request_id"], ["approval_requests.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["decider_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("request_id", "decider_user_id"),
        sa.CheckConstraint(
            "decision IN ('approve', 'reject')", name="ck_approval_decisions_decision"
        ),
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION block_self_approval_decision()
        RETURNS TRIGGER AS $$
        DECLARE
            req_user uuid;
        BEGIN
            SELECT requested_by INTO req_user
            FROM approval_requests
            WHERE id = NEW.request_id;
            IF req_user = NEW.decider_user_id THEN
                RAISE EXCEPTION 'Requester cannot decide their own approval request';
            END IF;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_approval_decisions_no_self_approval
        BEFORE INSERT ON approval_decisions
        FOR EACH ROW EXECUTE FUNCTION block_self_approval_decision();
        """
    )

    # 5. penalties (B08, D06 §5)
    op.create_table(
        "penalties",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("obligation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("period_key", sa.Text(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("rule_value", sa.Numeric(14, 2), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'applied'"), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("waived_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("waived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("waived_reason", sa.Text(), nullable=True),
        sa.Column("approval_request_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["obligation_id"], ["contribution_obligations.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["waived_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["approval_request_id"], ["approval_requests.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("obligation_id", "period_key", name="uq_penalties_obligation_period"),
        sa.CheckConstraint("type IN ('fixed', 'percentage')", name="ck_penalties_type"),
        sa.CheckConstraint("status IN ('applied', 'waived')", name="ck_penalties_status"),
        sa.CheckConstraint("amount > 0", name="ck_penalties_amount"),
    )
    op.create_index("ix_penalties_group_status", "penalties", ["group_id", "status"])

    # 6. payouts (B09, D06 §5)
    op.create_table(
        "payouts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("round_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recipient_membership_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("gross_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column(
            "deduction_amount",
            sa.Numeric(14, 2),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column("net_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("prepared_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approval_request_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("paid_on", sa.Date(), nullable=True),
        sa.Column("method", sa.Text(), nullable=True),
        sa.Column("reference", sa.Text(), nullable=True),
        sa.Column("completed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["round_id"], ["contribution_rounds.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["recipient_membership_id"], ["memberships.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["prepared_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["approval_request_id"], ["approval_requests.id"]),
        sa.ForeignKeyConstraint(["completed_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'completed', 'cancelled')",
            name="ck_payouts_status",
        ),
        sa.CheckConstraint(
            "method IS NULL OR method IN ('cash', 'bank_transfer', 'mobile_money')",
            name="ck_payouts_method",
        ),
        sa.CheckConstraint("gross_amount >= 0", name="ck_payouts_gross_amount"),
        sa.CheckConstraint("deduction_amount >= 0", name="ck_payouts_deduction_amount"),
        sa.CheckConstraint(
            "net_amount = gross_amount - deduction_amount",
            name="ck_payouts_net_math",
        ),
    )
    op.create_index(
        "uq_payouts_round_active",
        "payouts",
        ["round_id"],
        unique=True,
        postgresql_where=sa.text("status <> 'cancelled'"),
    )
    op.create_index("ix_payouts_group_status", "payouts", ["group_id", "status"])
    op.execute(
        "CREATE TRIGGER trg_payouts_updated_at "
        "BEFORE UPDATE ON payouts FOR EACH ROW EXECUTE FUNCTION set_updated_at();"
    )

    for table in _PHASE4_5_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")


def downgrade() -> None:
    for table in reversed(_PHASE4_5_TABLES):
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")

    op.execute("DROP TRIGGER IF EXISTS trg_payouts_updated_at ON payouts;")
    op.drop_index("ix_payouts_group_status", table_name="payouts")
    op.drop_index("uq_payouts_round_active", table_name="payouts")
    op.drop_table("payouts")

    op.drop_index("ix_penalties_group_status", table_name="penalties")
    op.drop_table("penalties")

    op.execute(
        "DROP TRIGGER IF EXISTS trg_approval_decisions_no_self_approval ON approval_decisions;"
    )
    op.execute("DROP FUNCTION IF EXISTS block_self_approval_decision();")
    op.drop_table("approval_decisions")

    op.drop_index("ix_approval_requests_subject", table_name="approval_requests")
    op.drop_index("ix_approval_requests_group_status", table_name="approval_requests")
    op.drop_table("approval_requests")

    op.drop_table("receipts")
    op.drop_table("receipt_counters")

    op.execute("DROP TRIGGER IF EXISTS trg_payments_verified_immutable ON payments;")
    op.execute("DROP FUNCTION IF EXISTS block_verified_payment_modification();")
    op.execute("DROP TRIGGER IF EXISTS trg_payments_updated_at ON payments;")
    op.drop_index("uq_payments_group_method_reference", table_name="payments")
    op.drop_index("ix_payments_group_membership_created", table_name="payments")
    op.drop_index("ix_payments_group_status_created", table_name="payments")
    op.drop_index("ix_payments_obligation_id", table_name="payments")
    op.drop_table("payments")

    op.execute("DROP TRIGGER IF EXISTS trg_ledger_entries_immutable ON ledger_entries;")
    op.execute("DROP FUNCTION IF EXISTS block_ledger_entry_modification();")
    op.drop_index("ix_ledger_entries_payout_id", table_name="ledger_entries")
    op.drop_index("ix_ledger_entries_payment_id", table_name="ledger_entries")
    op.drop_index("ix_ledger_entries_group_round", table_name="ledger_entries")
    op.drop_index("ix_ledger_entries_group_type_occurred", table_name="ledger_entries")
    op.drop_index("ix_ledger_entries_group_occurred", table_name="ledger_entries")
    op.drop_index("uq_ledger_entries_reverses", table_name="ledger_entries")
    op.drop_table("ledger_entries")
    op.drop_table("ledger_counters")

    op.drop_index("ix_document_links_entity", table_name="document_links")
    op.drop_table("document_links")
    op.drop_index("ix_documents_group_kind", table_name="documents")
    op.drop_table("documents")
