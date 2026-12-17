import enum
from datetime import datetime

from sqlalchemy import CHAR, BigInteger, DateTime, Enum, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class UserStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    LIMITED = "LIMITED"
    BANNED = "BANNED"


class UserRole(str, enum.Enum):
    USER = "USER"
    AUDITOR = "AUDITOR"
    ADMIN = "ADMIN"


class User(Base, IdMixin, TimestampMixin):
    """DB-01 user：学号即账号，密码 bcrypt，手机号确定性加密存储。"""

    __tablename__ = "user"
    __table_args__ = (
        UniqueConstraint("student_no", name="uk_student_no"),
        UniqueConstraint("phone", name="uk_phone"),
        Index("idx_campus_status", "campus_id", "status"),
        {"comment": "用户"},
    )

    student_no: Mapped[str] = mapped_column(String(20), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    must_change_pwd: Mapped[bool] = mapped_column(nullable=False, default=True, server_default="1")
    nickname: Mapped[str] = mapped_column(String(32), nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    college: Mapped[str] = mapped_column(String(50), nullable=False)
    grade: Mapped[str] = mapped_column(String(20), nullable=False)
    campus_id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), nullable=False)

    # 架构文档 DB-01 写作 VARCHAR(20)，但 AES 密文长度远超 20，此处按实际需要放宽
    phone: Mapped[str] = mapped_column(String(255), nullable=False, comment="AES 加密存储")
    phone_tail: Mapped[str] = mapped_column(CHAR(4), nullable=False, comment="脱敏展示用后四位")

    violation_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    status: Mapped[UserStatus] = mapped_column(
        Enum(UserStatus, name="user_status", native_enum=True, length=16),
        nullable=False,
        default=UserStatus.ACTIVE,
        server_default=UserStatus.ACTIVE.value,
    )
    limited_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)
    banned_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, default=None)

    # 架构文档漏列角色，RBAC 必需，此处补齐
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role", native_enum=True, length=16),
        nullable=False,
        default=UserRole.USER,
        server_default=UserRole.USER.value,
    )
