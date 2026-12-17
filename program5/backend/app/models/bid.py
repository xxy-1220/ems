import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin, VersionMixin


class BidStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"


class TradeBid(Base, IdMixin, TimestampMixin, VersionMixin):
    """DB-08 trade_bid：同一买家对同一商品仅一条记录，再次出价视为修改并写 trade_bid_log。"""

    __tablename__ = "trade_bid"
    __table_args__ = (
        UniqueConstraint("item_id", "buyer_id", name="uk_item_buyer"),
        Index("idx_item_price", "item_id", "bid_price"),
        {"comment": "二手出价"},
    )

    item_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    buyer_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    bid_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    message: Mapped[str] = mapped_column(String(300), nullable=False, comment="留言，≥ 5 字")
    trade_place: Mapped[str] = mapped_column(String(100), nullable=False)
    trade_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[BidStatus] = mapped_column(
        Enum(BidStatus, name="bid_status", native_enum=True, length=16),
        nullable=False,
        default=BidStatus.ACTIVE,
        server_default=BidStatus.ACTIVE.value,
    )
    is_highest: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")


class TradeBidLog(Base, IdMixin):
    """出价修改历史：追加写，不更新不删除（架构 6.2 DB-08）。"""

    __tablename__ = "trade_bid_log"
    __table_args__ = (Index("idx_bid_log_item", "item_id", "created_at"), {"comment": "出价修改历史（追加写）"})

    bid_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    item_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    buyer_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    bid_price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
