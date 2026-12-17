"""二手出价 trade_bid / trade_bid_log 与预订订单 trade_order

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-17

对应架构文档 DB-08 与 DB-09。API-BID-03 出参含 order_id，故本轮一并建 trade_order 表并在
卖家确认出价时创建预订订单（BR-07 由 active_item_id 生成列 + 唯一索引兜底）；
双确认、取消与顺延（API-ORDER-*）留待 order 模块。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

bid_status = sa.Enum("ACTIVE", "ACCEPTED", "REJECTED", "CANCELED", "EXPIRED", name="bid_status")
order_status = sa.Enum("RESERVED", "COMPLETED", "CANCELED", "EXPIRED", name="order_status")
settle_mode = sa.Enum("BOTH", "SINGLE", name="settle_mode")


def upgrade() -> None:
    op.create_table(
        "trade_bid",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer, "sqlite"), autoincrement=True, nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("buyer_id", sa.BigInteger(), nullable=False),
        sa.Column("bid_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("message", sa.String(length=300), nullable=False, comment="留言，≥ 5 字"),
        sa.Column("trade_place", sa.String(length=100), nullable=False),
        sa.Column("trade_at", sa.DateTime(), nullable=False),
        sa.Column("status", bid_status, nullable=False, server_default="ACTIVE"),
        sa.Column("is_highest", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trade_bid")),
        sa.UniqueConstraint("item_id", "buyer_id", name="uk_item_buyer"),
        comment="二手出价",
    )
    op.create_index("idx_item_price", "trade_bid", ["item_id", "bid_price"])

    op.create_table(
        "trade_bid_log",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer, "sqlite"), autoincrement=True, nullable=False),
        sa.Column("bid_id", sa.BigInteger(), nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("buyer_id", sa.BigInteger(), nullable=False),
        sa.Column("bid_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trade_bid_log")),
        comment="出价修改历史（追加写）",
    )
    op.create_index("idx_bid_log_item", "trade_bid_log", ["item_id", "created_at"])

    op.create_table(
        "trade_order",
        sa.Column("id", sa.BigInteger().with_variant(sa.Integer, "sqlite"), autoincrement=True, nullable=False),
        sa.Column("order_no", sa.String(length=32), nullable=False),
        sa.Column("item_id", sa.BigInteger(), nullable=False),
        sa.Column("bid_id", sa.BigInteger(), nullable=False),
        sa.Column("buyer_id", sa.BigInteger(), nullable=False),
        sa.Column("seller_id", sa.BigInteger(), nullable=False),
        sa.Column("listed_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("deal_price", sa.Numeric(10, 2), nullable=True, comment="取被确认的出价"),
        sa.Column("trade_place", sa.String(length=100), nullable=False),
        sa.Column("trade_at", sa.DateTime(), nullable=False),
        sa.Column("status", order_status, nullable=False, server_default="RESERVED"),
        sa.Column(
            "active_item_id",
            sa.BigInteger(),
            sa.Computed("CASE WHEN status = 'RESERVED' THEN item_id ELSE NULL END", persisted=True),
            nullable=True,
        ),
        sa.Column("buyer_confirmed_at", sa.DateTime(), nullable=True),
        sa.Column("seller_confirmed_at", sa.DateTime(), nullable=True),
        sa.Column("settle_mode", settle_mode, nullable=True),
        sa.Column("canceled_by", sa.BigInteger(), nullable=True),
        sa.Column("cancel_reason", sa.String(length=200), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trade_order")),
        sa.UniqueConstraint("order_no", name="uk_order_no"),
        sa.UniqueConstraint("active_item_id", name="uk_active_order"),
        comment="交易订单",
    )
    op.create_index("idx_order_buyer", "trade_order", ["buyer_id", "status"])
    op.create_index("idx_order_seller", "trade_order", ["seller_id", "status"])


def downgrade() -> None:
    op.drop_index("idx_order_seller", table_name="trade_order")
    op.drop_index("idx_order_buyer", table_name="trade_order")
    op.drop_table("trade_order")
    op.drop_index("idx_bid_log_item", table_name="trade_bid_log")
    op.drop_table("trade_bid_log")
    op.drop_index("idx_item_price", table_name="trade_bid")
    op.drop_table("trade_bid")
