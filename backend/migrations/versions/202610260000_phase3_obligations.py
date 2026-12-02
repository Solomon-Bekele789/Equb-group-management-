"""Phase 3 schema: contribution obligations and payment state function (D06 §2, §5).

Revision ID: 202610260000
Revises: 202610250000
Create Date: 2026-10-26 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "202610260000"
down_revision: Union[str, Sequence[str], None] = "202610250000"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Create contribution_obligations table
    op.create_table(
        "contribution_obligations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("group_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("round_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("membership_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("base_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("penalty_amount", sa.Numeric(14, 2), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "verified_amount", sa.Numeric(14, 2), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("status", sa.Text(), server_default=sa.text("'open'"), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("grace_ends_on", sa.Date(), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["group_id"], ["equb_groups.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["round_id"], ["contribution_rounds.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["membership_id"], ["memberships.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "round_id", "membership_id", name="uq_contribution_obligations_round_member"
        ),
        sa.CheckConstraint(
            "status IN ('open', 'paid', 'cancelled')",
            name="ck_contribution_obligations_status",
        ),
        sa.CheckConstraint(
            "verified_amount >= 0",
            name="ck_contribution_obligations_verified_amount",
        ),
    )
    op.create_index(
        "ix_contribution_obligations_group_membership",
        "contribution_obligations",
        ["group_id", "membership_id"],
    )
    op.create_index(
        "ix_contribution_obligations_group_status_due",
        "contribution_obligations",
        ["group_id", "status", "due_on"],
    )

    # 2. Updated_at trigger
    op.execute("""
        CREATE TRIGGER trg_contribution_obligations_updated_at
        BEFORE UPDATE ON contribution_obligations
        FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """)

    # 3. SQL function fn_payment_state (D06 §2)
    op.execute("""
        CREATE OR REPLACE FUNCTION fn_payment_state(
            p_status text,
            p_verified_amount numeric,
            p_base_amount numeric,
            p_penalty_amount numeric,
            p_due_on date,
            p_grace_ends_on date,
            p_timezone text
        ) RETURNS text AS $$
        DECLARE
            v_today date := (CURRENT_TIMESTAMP AT TIME ZONE coalesce(p_timezone, 'Africa/Addis_Ababa'))::date;
        BEGIN
            IF p_status = 'cancelled' THEN
                RETURN 'cancelled';
            ELSIF p_verified_amount >= (p_base_amount + p_penalty_amount) THEN
                RETURN 'paid';
            ELSIF p_verified_amount > 0 AND v_today <= p_due_on THEN
                RETURN 'partial';
            ELSIF p_verified_amount = 0 AND v_today <= p_due_on THEN
                RETURN 'pending';
            ELSIF v_today > p_due_on AND v_today <= p_grace_ends_on THEN
                RETURN 'late';
            ELSIF v_today > p_grace_ends_on THEN
                RETURN 'overdue';
            ELSE
                RETURN 'pending';
            END IF;
        END;
        $$ LANGUAGE plpgsql STABLE;
    """)


def downgrade() -> None:
    op.execute(
        "DROP FUNCTION IF EXISTS fn_payment_state(text, numeric, numeric, numeric, date, date, text);"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_contribution_obligations_updated_at ON contribution_obligations;"
    )
    op.drop_index(
        "ix_contribution_obligations_group_status_due", table_name="contribution_obligations"
    )
    op.drop_index(
        "ix_contribution_obligations_group_membership", table_name="contribution_obligations"
    )
    op.drop_table("contribution_obligations")
