import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Computed,
    DateTime,
    Enum,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin, VersionMixin
from app.models.claim import SettleMode


class OrderStatus(str, enum.Enum):
    RESERVED = "RESERVED"
    COMPLETED = "COMPLETED"
    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"


class TradeOrder(Base, IdMixin, TimestampMixin, VersionMixin):
    """DB-09 trade_order：出价被确认时创建预订订单。

    本轮只建单（API-BID-03 出参 order_id），双确认、取消与顺延由 order 模块实现。
    active_item_id + 唯一索引保证「同一商品仅一条有效预订」（BR-07）。
    """

    __tablename__ = "trade_order"
    __table_args__ = (
        UniqueConstraint("order_no", name="uk_order_no"),
        UniqueConstraint("active_item_id", name="uk_active_order"),
        Index("idx_order_buyer", "buyer_id", "status"),
        Index("idx_order_seller", "seller_id", "status"),
        {"comment": "交易订单"},
    )

    order_no: Mapped[str] = mapped_column(String(32), nullable=False)
    item_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    bid_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    buyer_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    seller_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    listed_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    deal_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True, comment="取被确认的出价")
    trade_place: Mapped[str] = mapped_column(String(100), nullable=False)
    trade_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[OrderStatus] = mapped_column(
        Enum(OrderStatus, name="order_status", native_enum=True, length=16),
        nullable=False,
        default=OrderStatus.RESERVED,
        server_default=OrderStatus.RESERVED.value,
    )
    # 架构 DB-09 未列顺延计数，AC-05-08「最多顺延 3 次」需要落库，按 AGENTS.md 第 7 节补齐
    extend_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0", comment="顺延次数"
    )
    # 生成列只在校验期有值，唯一索引即「同一商品仅一条有效预订」
    active_item_id: Mapped[int | None] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        Computed("CASE WHEN status = 'RESERVED' THEN item_id ELSE NULL END", persisted=True),
        nullable=True,
    )
    buyer_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    seller_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    settle_mode: Mapped[SettleMode | None] = mapped_column(
        Enum(SettleMode, name="settle_mode", native_enum=True, length=16), nullable=True
    )
    canceled_by: Mapped[int | None] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=True)
    cancel_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
