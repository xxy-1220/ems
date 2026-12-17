from sqlalchemy import Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class Category(Base, IdMixin, TimestampMixin):
    """物品分类（DB-03）：scope 区分失物 / 二手 / 通用。"""

    __tablename__ = "category"

    name: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    scope: Mapped[str] = mapped_column(String(16), nullable=False, default="both")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class Campus(Base, IdMixin, TimestampMixin):
    """校区（DB-04）：发布与筛选的地点维度。"""

    __tablename__ = "campus"

    name: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
