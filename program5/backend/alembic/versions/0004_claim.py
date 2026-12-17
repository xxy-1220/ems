"""认领申请表 claim_application

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-17

对应架构文档 DB-07。生成列 active_item_id + 唯一索引保证「同一物品仅一条待审批」（BR-03）。
架构文档未列 version，按 AGENTS.md 第 7 节为可改状态表补齐乐观锁列。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

claim_status = sa.Enum("WAIT", "APPROVED", "REJECTED", "CANCELED", "EXPIRED", name="claim_status")
settle_mode = sa.Enum("BOTH", "SINGLE", name="settle_mode")


def upgrade() -> None:
    op.create_table(
        "claim_application",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer, "sqlite"), autoincrement=True, nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("applicant_id", sa.BigInteger(), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False, comment="认领说明，≥ 20 字"),
        sa.Column("features", sa.String(length=300), nullable=False, comment="物品特征"),
        sa.Column("evidence_images", sa.JSON(), nullable=True),
        sa.Column("answer_hash", sa.String(length=255), nullable=True),
        sa.Column("answer_correct", sa.Boolean(), nullable=True),
        sa.Column("status", claim_status, nullable=False, server_default="WAIT"),
        sa.Column(
            "active_item_id",
            sa.BigInteger(),
            sa.Computed("CASE WHEN status = 'WAIT' THEN item_id ELSE NULL END", persisted=True),
            nullable=True,
        ),
        sa.Column("reviewed_by", sa.BigInteger(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("reject_reason", sa.String(length=200), nullable=True),
        sa.Column("handover_place", sa.String(length=100), nullable=True),
        sa.Column("handover_at", sa.DateTime(), nullable=True),
        sa.Column("deliver_confirmed_at", sa.DateTime(), nullable=True),
        sa.Column("receive_confirmed_at", sa.DateTime(), nullable=True),
        sa.Column("settle_mode", settle_mode, nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_claim_application")),
        sa.UniqueConstraint("active_item_id", name="uk_active_claim"),
        comment="认领申请",
    )
    op.create_index("idx_claim_item_status", "claim_application", ["item_id", "status"])
    op.create_index("idx_claim_applicant", "claim_application", ["applicant_id", "created_at"])


def downgrade() -> None:
    op.drop_index("idx_claim_applicant", table_name="claim_application")
    op.drop_index("idx_claim_item_status", table_name="claim_application")
    op.drop_table("claim_application")
