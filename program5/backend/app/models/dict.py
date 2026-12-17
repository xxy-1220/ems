from sqlalchemy import Boolean, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class DictEntry(Base, IdMixin, TimestampMixin):
    """违规原因模板与敏感词库（FR-08-02）：dict_type 区分 REASON / SENSITIVE。

    分类与校区已有独立表，字典接口按 type 路由到对应表，不混存。
    """

    __tablename__ = "dict_entry"
    __table_args__ = (
        UniqueConstraint("dict_type", "name", name="uk_dict_name"),
        {"comment": "字典：违规原因模板 / 敏感词"},
    )

    dict_type: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    level: Mapped[str | None] = mapped_column(String(16), nullable=True, comment="敏感词分级：HIGH / MEDIUM / LOW")
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="1")
