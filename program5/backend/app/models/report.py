import enum
from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, Enum, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin, VersionMixin


class ReportTargetType(str, enum.Enum):
    ITEM = "ITEM"
    USER = "USER"


class ReportReasonType(str, enum.Enum):
    FAKE = "FAKE"
    BANNED_GOODS = "BANNED_GOODS"
    FRAUD = "FRAUD"
    HARASS = "HARASS"
    INFRINGE = "INFRINGE"
    OTHER = "OTHER"


class ReportStatus(str, enum.Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    RESOLVED = "RESOLVED"
    REJECTED = "REJECTED"
    APPEALING = "APPEALING"
    REVOKED = "REVOKED"


class ReportAction(str, enum.Enum):
    DISMISS = "DISMISS"
    REMOVE = "REMOVE"
    WARN = "WARN"
    LIMIT = "LIMIT"
    BAN = "BAN"


class Report(Base, IdMixin, TimestampMixin, VersionMixin):
    """DB-ENT-10 report：举报工单，重复举报合并到同一被举报对象（FR-07-03）。"""

    __tablename__ = "report"
    __table_args__ = (
        UniqueConstraint("report_no", name="uk_report_no"),
        Index("idx_report_target", "target_type", "target_id"),
        Index("idx_report_status", "status", "created_at"),
        {"comment": "举报工单"},
    )

    report_no: Mapped[str] = mapped_column(String(32), nullable=False)
    target_type: Mapped[ReportTargetType] = mapped_column(
        Enum(ReportTargetType, name="report_target_type", native_enum=True, length=16), nullable=False
    )
    target_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    reporter_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    reason_type: Mapped[ReportReasonType] = mapped_column(
        Enum(ReportReasonType, name="report_reason_type", native_enum=True, length=24), nullable=False
    )
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    evidence_images: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    status: Mapped[ReportStatus] = mapped_column(
        Enum(ReportStatus, name="report_status", native_enum=True, length=16),
        nullable=False,
        default=ReportStatus.PENDING,
        server_default=ReportStatus.PENDING.value,
    )
    handled_by: Mapped[int | None] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=True)
    handled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    action_taken: Mapped[str | None] = mapped_column(String(32), nullable=True)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
