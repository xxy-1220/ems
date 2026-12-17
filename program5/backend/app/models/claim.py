import enum
from datetime import datetime

from sqlalchemy import JSON, BigInteger, Boolean, Computed, DateTime, Enum, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin, VersionMixin


class ClaimStatus(str, enum.Enum):
    WAIT = "WAIT"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELED = "CANCELED"
    EXPIRED = "EXPIRED"


class SettleMode(str, enum.Enum):
    BOTH = "BOTH"
    SINGLE = "SINGLE"


class ClaimApplication(Base, IdMixin, TimestampMixin, VersionMixin):
    """DB-07 claim_application：同一物品仅一条待审批由生成列 + 唯一索引兜底（BR-03）。"""

    __tablename__ = "claim_application"
    __table_args__ = (
        UniqueConstraint("active_item_id", name="uk_active_claim"),
        Index("idx_claim_item_status", "item_id", "status"),
        Index("idx_claim_applicant", "applicant_id", "created_at"),
        {"comment": "认领申请"},
    )

    item_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    applicant_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False, comment="认领说明，≥ 20 字")
    features: Mapped[str] = mapped_column(String(300), nullable=False, comment="物品特征")
    evidence_images: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    answer_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    answer_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    status: Mapped[ClaimStatus] = mapped_column(
        Enum(ClaimStatus, name="claim_status", native_enum=True, length=16),
        nullable=False,
        default=ClaimStatus.WAIT,
        server_default=ClaimStatus.WAIT.value,
    )
    # 生成列只在待审批时有值，唯一索引即「同一物品仅一条待审批」
    active_item_id: Mapped[int | None] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        Computed("CASE WHEN status = 'WAIT' THEN item_id ELSE NULL END", persisted=True),
        nullable=True,
    )
    reviewed_by: Mapped[int | None] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    handover_place: Mapped[str | None] = mapped_column(String(100), nullable=True)
    handover_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    deliver_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    receive_confirmed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    settle_mode: Mapped[SettleMode | None] = mapped_column(
        Enum(SettleMode, name="settle_mode", native_enum=True, length=16), nullable=True
    )
