"""Phase 4 schema: ledger, documents, payments, receipts (D06 §5, §6, D03 B10a, B15, B07).

Revision ID: 202610270000
Revises: 202610260000
Create Date: 2026-10-27 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "202610270000"
down_revision: Union[str, Sequence[str], None] = "202610260000"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ─────────────────────────────────────────────────────
    # 1. ledger_counters
    # ─────────────────────────────────────────────────────
    op.create_table(
        "ledger_counters",
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("last_entry_no", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("last_hash", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("group_id"),
    )

    # ─────────────────────────────────────────────────────
    # 2. ledger_entries
    # ─────────────────────────────────────────────────────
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
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"]),
        sa.ForeignKeyConstraint(["round_id"], ["contribution_rounds.id"]),
        sa.ForeignKeyConstraint(["membership_id"], ["memberships.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(
            ["reverses_entry_id"],
            ["ledger_entries.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_id", "entry_no", name="uq_ledger_entries_group_entry_no"),
        sa.UniqueConstraint("reverses_entry_id", name="uq_ledger_entries_reverses"),
        sa.CheckConstraint(
            "type IN ('opening_balance','contribution','penalty','payout','fee',"
            "'expense','adjustment','reversal')",
            name="ck_ledger_entries_type",
        ),
        sa.CheckConstraint(
            "direction IN ('in','out')",
            name="ck_ledger_entries_direction",
        ),
        sa.CheckConstraint("amount > 0", name="ck_ledger_entries_amount_positive"),
    )
    op.create_index("ix_ledger_entries_group_occurred", "ledger_entries", ["group_id", "occurred_on"])
    op.create_index(
        "ix_ledger_entries_group_type_occurred", "ledger_entries", ["group_id", "type", "occurred_on"]
    )
    op.create_index("ix_ledger_entries_group_round", "ledger_entries", ["group_id", "round_id"])
    op.create_index("ix_ledger_entries_payment", "ledger_entries", ["payment_id"])
    op.create_index("ix_ledger_entries_payout", "ledger_entries", ["payout_id"])

    # Immutability trigger on ledger_entries (D06 §8, D03 B10)
    op.execute("""
        CREATE OR REPLACE FUNCTION fn_ledger_entries_immutable()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'ledger_entries rows are immutable';
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER trg_ledger_entries_immutable
        BEFORE UPDATE OR DELETE ON ledger_entries
        FOR EACH ROW EXECUTE FUNCTION fn_ledger_entries_immutable();
    """)

    # ─────────────────────────────────────────────────────
    # 3. documents
    # ─────────────────────────────────────────────────────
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
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.Text(), nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"]),
        sa.ForeignKeyConstraint(["uploaded_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_path", name="uq_documents_storage_path"),
        sa.CheckConstraint(
            "kind IN ('payment_evidence','payout_evidence','expense_evidence','meeting_minutes',"
            "'group_agreement','receipt_pdf','report','avatar')",
            name="ck_documents_kind",
        ),
    )
    op.create_index("ix_documents_group_kind", "documents", ["group_id", "kind"])
    op.create_index("ix_documents_uploaded_by", "documents", ["uploaded_by"])

    # ─────────────────────────────────────────────────────
    # 4. document_links
    # ─────────────────────────────────────────────────────
    op.create_table(
        "document_links",
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("document_id", "entity_type", "entity_id"),
    )
    op.create_index("ix_document_links_entity", "document_links", ["entity_type", "entity_id"])

    # ─────────────────────────────────────────────────────
    # 5. payments
    # ─────────────────────────────────────────────────────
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
        sa.Column("principal_amount", sa.Numeric(14, 2), server_default=sa.text("0"), nullable=False),
        sa.Column("penalty_amount", sa.Numeric(14, 2), server_default=sa.text("0"), nullable=False),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("paid_on", sa.Date(), nullable=False),
        sa.Column("reference", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'submitted'"), nullable=False),
        sa.Column("submitted_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("recorded_for_member", sa.Boolean(), server_default=sa.text("false"), nullable=False),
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
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"]),
        sa.ForeignKeyConstraint(
            ["obligation_id"], ["contribution_obligations.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["membership_id"], ["memberships.id"]),
        sa.ForeignKeyConstraint(["submitted_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["verified_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["rejected_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        # Unique active reference per method per group (partial; enforced in service too)
        sa.UniqueConstraint(
            "group_id", "method", "reference", name="uq_payments_group_method_reference"
        ),
        sa.CheckConstraint(
            "status IN ('submitted','verified','rejected','reversed')",
            name="ck_payments_status",
        ),
        sa.CheckConstraint(
            "method IN ('cash','bank_transfer','mobile_money')",
            name="ck_payments_method",
        ),
        sa.CheckConstraint("amount > 0", name="ck_payments_amount_positive"),
        sa.CheckConstraint(
            "principal_amount >= 0 AND penalty_amount >= 0",
            name="ck_payments_split_non_negative",
        ),
    )
    op.create_index("ix_payments_obligation", "payments", ["obligation_id"])
    op.create_index(
        "ix_payments_group_status_created", "payments", ["group_id", "status", "created_at"]
    )
    op.create_index(
        "ix_payments_group_membership_created",
        "payments",
        ["group_id", "membership_id", "created_at"],
    )

    # updated_at trigger for payments
    op.execute("""
        CREATE TRIGGER trg_payments_updated_at
        BEFORE UPDATE ON payments
        FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)

    # Now add FK from ledger_entries.payment_id to payments
    op.create_foreign_key(
        "fk_ledger_entries_payment_id",
        "ledger_entries",
        "payments",
        ["payment_id"],
        ["id"],
    )

    # ─────────────────────────────────────────────────────
    # 6. receipt_counters
    # ─────────────────────────────────────────────────────
    op.create_table(
        "receipt_counters",
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("last_no", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("group_id"),
    )

    # ─────────────────────────────────────────────────────
    # 7. receipts
    # ─────────────────────────────────────────────────────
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
        sa.Column(
            "issued_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("issued_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"]),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["issued_by"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("payment_id", name="uq_receipts_payment"),
        sa.UniqueConstraint("group_id", "receipt_no", name="uq_receipts_group_receipt_no"),
    )
    op.create_index("ix_receipts_group", "receipts", ["group_id"])


def downgrade() -> None:
    op.drop_index("ix_receipts_group", table_name="receipts")
    op.drop_table("receipts")
    op.drop_table("receipt_counters")
    op.drop_constraint(
        "fk_ledger_entries_payment_id", "ledger_entries", type_="foreignkey"
    )
    op.execute("DROP TRIGGER IF EXISTS trg_payments_updated_at ON payments;")
    op.drop_index("ix_payments_group_membership_created", table_name="payments")
    op.drop_index("ix_payments_group_status_created", table_name="payments")
    op.drop_index("ix_payments_obligation", table_name="payments")
    op.drop_table("payments")
    op.drop_index("ix_document_links_entity", table_name="document_links")
    op.drop_table("document_links")
    op.drop_index("ix_documents_uploaded_by", table_name="documents")
    op.drop_index("ix_documents_group_kind", table_name="documents")
    op.drop_table("documents")
    op.execute("DROP TRIGGER IF EXISTS trg_ledger_entries_immutable ON ledger_entries;")
    op.execute("DROP FUNCTION IF EXISTS fn_ledger_entries_immutable();")
    op.drop_index("ix_ledger_entries_payout", table_name="ledger_entries")
    op.drop_index("ix_ledger_entries_payment", table_name="ledger_entries")
    op.drop_index("ix_ledger_entries_group_round", table_name="ledger_entries")
    op.drop_index("ix_ledger_entries_group_type_occurred", table_name="ledger_entries")
    op.drop_index("ix_ledger_entries_group_occurred", table_name="ledger_entries")
    op.drop_table("ledger_entries")
    op.drop_table("ledger_counters")
