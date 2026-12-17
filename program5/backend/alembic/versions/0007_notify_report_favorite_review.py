"""站内信、举报、收藏、评价、审计日志、违规记录与字典

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-17

对应架构 6.1 ENT-02 / ENT-10 / ENT-11 / ENT-12 / ENT-14 / ENT-15 与 6.3 辅助表；
违规原因模板与敏感词库按 FR-08-02 统一放在 dict_entry，分类与校区沿用既有表。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

notification_type = sa.Enum("BUSINESS", "SYSTEM", name="notification_type")
report_target_type = sa.Enum("ITEM", "USER", name="report_target_type")
report_reason_type = sa.Enum(
    "FAKE", "BANNED_GOODS", "FRAUD", "HARASS", "INFRINGE", "OTHER", name="report_reason_type"
)
report_status = sa.Enum(
    "PENDING", "PROCESSING", "RESOLVED", "REJECTED", "APPEALING", "REVOKED", name="report_status"
)


def _id_column() -> sa.Column:
    return sa.Column(
        "id", sa.BigInteger().with_variant(sa.Integer, "sqlite"), autoincrement=True, nullable=False
    )


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "notification",
        _id_column(),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("type", notification_type, nullable=False, server_default="BUSINESS"),
        sa.Column("event", sa.String(length=32), nullable=False),
        sa.Column("title", sa.String(length=80), nullable=False),
        sa.Column("body", sa.String(length=300), nullable=True),
        sa.Column("ref_type", sa.String(length=16), nullable=True),
        sa.Column("ref_id", sa.BigInteger(), nullable=True),
        sa.Column("read_at", sa.DateTime(), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notification")),
        comment="站内信",
    )
    op.create_index("idx_user_read", "notification", ["user_id", "read_at"])

    op.create_table(
        "report",
        _id_column(),
        sa.Column("report_no", sa.String(length=32), nullable=False),
        sa.Column("target_type", report_target_type, nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("reporter_id", sa.BigInteger(), nullable=False),
        sa.Column("reason_type", report_reason_type, nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("evidence_images", sa.JSON(), nullable=True),
        sa.Column("status", report_status, nullable=False, server_default="PENDING"),
        sa.Column("handled_by", sa.BigInteger(), nullable=True),
        sa.Column("handled_at", sa.DateTime(), nullable=True),
        sa.Column("action_taken", sa.String(length=32), nullable=True),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_report")),
        sa.UniqueConstraint("report_no", name="uk_report_no"),
        comment="举报工单",
    )
    op.create_index("idx_report_target", "report", ["target_type", "target_id"])
    op.create_index("idx_report_status", "report", ["status", "created_at"])

    op.create_table(
        "favorite",
        _id_column(),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_favorite")),
        sa.UniqueConstraint("user_id", "item_id", name="uk_user_item"),
        comment="收藏",
    )
    op.create_index("idx_favorite_user", "favorite", ["user_id", "created_at"])

    op.create_table(
        "review",
        _id_column(),
        sa.Column("order_id", sa.BigInteger(), nullable=False),
        sa.Column("from_user", sa.BigInteger(), nullable=False),
        sa.Column("to_user", sa.BigInteger(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("content", sa.String(length=500), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_review")),
        sa.UniqueConstraint("order_id", "from_user", name="uk_order_from"),
        comment="交易评价",
    )
    op.create_index("idx_review_to_user", "review", ["to_user", "created_at"])

    op.create_table(
        "audit_log",
        _id_column(),
        sa.Column("operator_id", sa.BigInteger(), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("target_type", sa.String(length=16), nullable=True),
        sa.Column("target_id", sa.BigInteger(), nullable=True),
        sa.Column("before", sa.JSON(), nullable=True),
        sa.Column("after", sa.JSON(), nullable=True),
        sa.Column("ip", sa.String(length=45), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
        comment="后台操作日志（只读）",
    )
    op.create_index("idx_audit_operator", "audit_log", ["operator_id", "created_at"])

    op.create_table(
        "user_violation",
        _id_column(),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("type", sa.String(length=32), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.String(length=200), nullable=True),
        sa.Column("report_id", sa.BigInteger(), nullable=True),
        sa.Column("operator_id", sa.BigInteger(), nullable=True),
        sa.Column("start_at", sa.DateTime(), nullable=False),
        sa.Column("end_at", sa.DateTime(), nullable=True),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_violation")),
        comment="用户违规记录",
    )
    op.create_index("idx_violation_user", "user_violation", ["user_id", "start_at"])

    op.create_table(
        "dict_entry",
        _id_column(),
        sa.Column("dict_type", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("level", sa.String(length=16), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="1"),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dict_entry")),
        sa.UniqueConstraint("dict_type", "name", name="uk_dict_name"),
        comment="字典：违规原因模板 / 敏感词",
    )


def downgrade() -> None:
    op.drop_table("dict_entry")
    op.drop_index("idx_violation_user", table_name="user_violation")
    op.drop_table("user_violation")
    op.drop_index("idx_audit_operator", table_name="audit_log")
    op.drop_table("audit_log")
    op.drop_index("idx_review_to_user", table_name="review")
    op.drop_table("review")
    op.drop_index("idx_favorite_user", table_name="favorite")
    op.drop_table("favorite")
    op.drop_index("idx_report_status", table_name="report")
    op.drop_index("idx_report_target", table_name="report")
    op.drop_table("report")
    op.drop_index("idx_user_read", table_name="notification")
    op.drop_table("notification")
