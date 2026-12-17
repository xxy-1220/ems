"""用户表 user（DB-01）

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-14

与架构文档 DB-01 的差异（v1.1 已同步回写架构文档）：
1. phone 由 VARCHAR(20) 放宽为 VARCHAR(255)：AES-SIV 密文 base64 后约 36 字符，20 位存不下；
2. 新增 role 列（USER / AUDITOR / ADMIN）：RBAC 需要；
3. 新增 last_login_at：PRD 要求记录最近登录时间。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

user_status = sa.Enum("ACTIVE", "LIMITED", "BANNED", name="user_status")
user_role = sa.Enum("USER", "AUDITOR", "ADMIN", name="user_role")


def upgrade() -> None:
    op.create_table(
        "user",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("student_no", sa.String(length=20), nullable=False, comment="登录账号"),
        sa.Column("password_hash", sa.String(length=255), nullable=False, comment="bcrypt"),
        sa.Column("must_change_pwd", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("nickname", sa.String(length=32), nullable=False),
        sa.Column("avatar_url", sa.String(length=255), nullable=True),
        sa.Column("college", sa.String(length=50), nullable=False),
        sa.Column("grade", sa.String(length=20), nullable=False),
        sa.Column("campus_id", sa.BigInteger(), nullable=False),
        sa.Column("phone", sa.String(length=255), nullable=False, comment="AES 加密存储"),
        sa.Column("phone_tail", sa.CHAR(length=4), nullable=False, comment="脱敏展示用后四位"),
        sa.Column("violation_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", user_status, nullable=False, server_default="ACTIVE"),
        sa.Column("limited_until", sa.DateTime(), nullable=True),
        sa.Column("banned_until", sa.DateTime(), nullable=True),
        sa.Column("role", user_role, nullable=False, server_default="USER"),
        sa.Column("last_login_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user")),
        sa.UniqueConstraint("student_no", name="uk_student_no"),
        sa.UniqueConstraint("phone", name="uk_phone"),
        comment="用户",
    )
    op.create_index("idx_campus_status", "user", ["campus_id", "status"])


def downgrade() -> None:
    op.drop_index("idx_campus_status", table_name="user")
    op.drop_table("user")
