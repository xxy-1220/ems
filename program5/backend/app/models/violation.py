from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class UserViolation(Base, IdMixin, TimestampMixin):
    """DB-ENT-02 user_violation：违规类型、处罚动作与期限，管理端可见具体原因。"""

    __tablename__ = "user_violation"
    __table_args__ = (
        Index("idx_violation_user", "user_id", "start_at"),
        {"comment": "用户违规记录"},
    )

    user_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    type: Mapped[str] = mapped_column(String(32), nullable=False, comment="CANCEL / REPORT / CONTENT")
    action: Mapped[str] = mapped_column(String(32), nullable=False, comment="WARN / LIMIT / BAN / CANCEL")
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    report_id: Mapped[int | None] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=True)
    operator_id: Mapped[int | None] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=True)
    start_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
