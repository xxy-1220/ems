from sqlalchemy import BigInteger, Index, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class Favorite(Base, IdMixin, TimestampMixin):
    """DB-ENT-15 favorite：收藏，uk_user_item 保证同一用户对同一信息仅一条。"""

    __tablename__ = "favorite"
    __table_args__ = (
        UniqueConstraint("user_id", "item_id", name="uk_user_item"),
        Index("idx_favorite_user", "user_id", "created_at"),
        {"comment": "收藏"},
    )

    user_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
    item_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)
