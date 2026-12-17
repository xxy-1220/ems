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
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin, VersionMixin


class ItemType(str, enum.Enum):
    LOST = "LOST"
    FOUND = "FOUND"
    SALE = "SALE"


class ItemCondition(str, enum.Enum):
    NEW = "NEW"
    LIKE_NEW = "LIKE_NEW"
    LIGHT_USED = "LIGHT_USED"
    USED = "USED"


class ItemStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    PENDING = "PENDING"
    REJECTED = "REJECTED"
    PUBLISHED = "PUBLISHED"
    CLAIMING = "CLAIMING"
    TO_HANDOVER = "TO_HANDOVER"
    RETURNED = "RETURNED"
    ON_SALE = "ON_SALE"
    RESERVED = "RESERVED"
    SOLD = "SOLD"
    CLOSED = "CLOSED"
    OFF_SHELF = "OFF_SHELF"
    EXPIRED = "EXPIRED"
    REMOVED = "REMOVED"


class Item(Base, IdMixin, TimestampMixin, VersionMixin):
    """DB-05 item：失物、招领、二手三类信息共用一张表，type 决定专属字段。"""

    __tablename__ = "item"
    __table_args__ = (
        UniqueConstraint("item_no", name="uk_item_no"),
        Index("idx_search", "type", "status", "campus_id", "category_id", "published_at"),
        Index("idx_expire", "status", "expire_at"),
        Index("idx_publisher", "publisher_id", "status"),
        {"comment": "信息（失物 / 招领 / 二手）"},
    )

    item_no: Mapped[str] = mapped_column(String(32), nullable=False, comment="LF/TR + 日期 + 4 位序号")
    type: Mapped[ItemType] = mapped_column(
        Enum(ItemType, name="item_type", native_enum=True, length=16), nullable=False
    )
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    category_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    campus_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    location_text: Mapped[str] = mapped_column(String(100), nullable=False)
    happened_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    original_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    item_condition: Mapped[ItemCondition | None] = mapped_column(
        Enum(ItemCondition, name="item_condition", native_enum=True, length=16), nullable=True
    )
    negotiable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    description: Mapped[str] = mapped_column(String(1000), nullable=False)
    verify_question: Mapped[str | None] = mapped_column(String(60), nullable=True)
    verify_answer_hash: Mapped[str | None] = mapped_column(String(255), nullable=True, comment="SHA-256 加盐哈希")
    status: Mapped[ItemStatus] = mapped_column(
        Enum(ItemStatus, name="item_status", native_enum=True, length=16),
        nullable=False,
        default=ItemStatus.DRAFT,
        server_default=ItemStatus.DRAFT.value,
    )
    publisher_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    view_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    expire_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    close_reason: Mapped[str | None] = mapped_column(String(100), nullable=True)
    risk_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ItemImage(Base, IdMixin, TimestampMixin):
    """图片单独成表，便于排序与后续封面沿用（架构 6.3）。"""

    __tablename__ = "item_image"
    __table_args__ = (Index("idx_item_image", "item_id", "sort"), {"comment": "信息图片"})

    item_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    url: Mapped[str] = mapped_column(String(255), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)


class ItemStatusLog(Base, IdMixin, TimestampMixin):
    """状态流水：每次流转追加一条，禁止 UPDATE / DELETE（架构 8.1）。"""

    __tablename__ = "item_status_log"
    __table_args__ = (Index("idx_item_status_log", "item_id", "created_at"), {"comment": "信息状态流水（追加写）"})

    item_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    from_status: Mapped[ItemStatus | None] = mapped_column(
        Enum(ItemStatus, name="item_status_log_from", native_enum=True, length=16), nullable=True
    )
    to_status: Mapped[ItemStatus] = mapped_column(
        Enum(ItemStatus, name="item_status_log_to", native_enum=True, length=16), nullable=False
    )
    operator_id: Mapped[int | None] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="user")
    remark: Mapped[str | None] = mapped_column(String(200), nullable=True)
