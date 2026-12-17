import enum
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Enum, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class NotificationType(str, enum.Enum):
    BUSINESS = "BUSINESS"
    SYSTEM = "SYSTEM"


class Notification(Base, IdMixin, TimestampMixin):
    """DB-ENT-12 notification：站内信，按业务 / 系统两类分开展示（FR-06-01）。"""

    __tablename__ = "notification"
    __table_args__ = (
        Index("idx_user_read", "user_id", "read_at"),
        {"comment": "站内信"},
    )

    user_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    type: Mapped[NotificationType] = mapped_column(
        Enum(NotificationType, name="notification_type", native_enum=True, length=16),
        nullable=False,
        default=NotificationType.BUSINESS,
        server_default=NotificationType.BUSINESS.value,
    )
    # event 用于同一事件去重（FR-06-02「同一事件不重复推送」）
    event: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(80), nullable=False)
    body: Mapped[str | None] = mapped_column(String(300), nullable=True)
    ref_type: Mapped[str | None] = mapped_column(String(16), nullable=True, comment="item / claim / bid / order / report")
    ref_id: Mapped[int | None] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
