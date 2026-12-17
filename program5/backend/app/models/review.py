from sqlalchemy import BigInteger, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class Review(Base, IdMixin, TimestampMixin):
    """DB-ENT-11 review：交易评价，uk_order_from 保证同一订单同一方仅评价一次。"""

    __tablename__ = "review"
    __table_args__ = (
        UniqueConstraint("order_id", "from_user", name="uk_order_from"),
        Index("idx_review_to_user", "to_user", "created_at"),
        {"comment": "交易评价"},
    )

    order_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    from_user: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    to_user: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False, comment="1—5 星")
    content: Mapped[str | None] = mapped_column(String(500), nullable=True)
