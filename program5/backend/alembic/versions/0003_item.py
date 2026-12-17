"""信息表 item、图片 item_image、状态流水 item_status_log

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-14

对应架构文档 DB-05 item、6.3 辅助表 item_image / item_status_log。
version 列由 VersionMixin 统一默认 1（架构文档写作 DEFAULT 0），用于乐观锁条件更新。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

item_type = sa.Enum("LOST", "FOUND", "SALE", name="item_type")
item_condition = sa.Enum("NEW", "LIKE_NEW", "LIGHT_USED", "USED", name="item_condition")
item_status = sa.Enum(
    "DRAFT",
    "PENDING",
    "REJECTED",
    "PUBLISHED",
    "CLAIMING",
    "TO_HANDOVER",
    "RETURNED",
    "ON_SALE",
    "RESERVED",
    "SOLD",
    "CLOSED",
    "OFF_SHELF",
    "EXPIRED",
    "REMOVED",
    name="item_status",
)
log_status_from = sa.Enum(
    "DRAFT",
    "PENDING",
    "REJECTED",
    "PUBLISHED",
    "CLAIMING",
    "TO_HANDOVER",
    "RETURNED",
    "ON_SALE",
    "RESERVED",
    "SOLD",
    "CLOSED",
    "OFF_SHELF",
    "EXPIRED",
    "REMOVED",
    name="item_status_log_from",
)
log_status_to = sa.Enum(
    "DRAFT",
    "PENDING",
    "REJECTED",
    "PUBLISHED",
    "CLAIMING",
    "TO_HANDOVER",
    "RETURNED",
    "ON_SALE",
    "RESERVED",
    "SOLD",
    "CLOSED",
    "OFF_SHELF",
    "EXPIRED",
    "REMOVED",
    name="item_status_log_to",
)


def upgrade() -> None:
    op.create_table(
        "item",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("item_no", sa.String(length=32), nullable=False, comment="LF/TR + 日期 + 4 位序号"),
        sa.Column("type", item_type, nullable=False),
        sa.Column("title", sa.String(length=80), nullable=False),
        sa.Column("category_id", sa.BigInteger(), nullable=False),
        sa.Column("campus_id", sa.BigInteger(), nullable=False),
        sa.Column("location_text", sa.String(length=100), nullable=False),
        sa.Column("happened_at", sa.DateTime(), nullable=False),
        sa.Column("price", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("original_price", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("item_condition", item_condition, nullable=True),
        sa.Column("negotiable", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("description", sa.String(length=1000), nullable=False),
        sa.Column("verify_question", sa.String(length=60), nullable=True),
        sa.Column("verify_answer_hash", sa.String(length=255), nullable=True),
        sa.Column("status", item_status, nullable=False, server_default="DRAFT"),
        sa.Column("publisher_id", sa.BigInteger(), nullable=False),
        sa.Column("view_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expire_at", sa.DateTime(), nullable=False),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.Column("close_reason", sa.String(length=100), nullable=True),
        sa.Column("risk_flag", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_item")),
        sa.UniqueConstraint("item_no", name="uk_item_no"),
        comment="信息（失物 / 招领 / 二手）",
    )
    op.create_index("idx_search", "item", ["type", "status", "campus_id", "category_id", "published_at"])
    op.create_index("idx_expire", "item", ["status", "expire_at"])
    op.create_index("idx_publisher", "item", ["publisher_id", "status"])

    op.create_table(
        "item_image",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("url", sa.String(length=255), nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_item_image")),
        comment="信息图片",
    )
    op.create_index("idx_item_image", "item_image", ["item_id", "sort"])

    op.create_table(
        "item_status_log",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("from_status", log_status_from, nullable=True),
        sa.Column("to_status", log_status_to, nullable=False),
        sa.Column("operator_id", sa.BigInteger(), nullable=True),
        sa.Column("source", sa.String(length=16), nullable=False, server_default="user"),
        sa.Column("remark", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_item_status_log")),
        comment="信息状态流水（追加写）",
    )
    op.create_index("idx_item_status_log", "item_status_log", ["item_id", "created_at"])


def downgrade() -> None:
    op.drop_index("idx_item_status_log", table_name="item_status_log")
    op.drop_table("item_status_log")
    op.drop_index("idx_item_image", table_name="item_image")
    op.drop_table("item_image")
    op.drop_index("idx_publisher", table_name="item")
    op.drop_index("idx_expire", table_name="item")
    op.drop_index("idx_search", table_name="item")
    op.drop_table("item")
