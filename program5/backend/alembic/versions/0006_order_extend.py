"""订单补顺延计数 trade_order.extend_count

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-17

AC-05-08「连续顺延最多 3 次，用尽后回到在售」需要每次预订记录顺延序号，
架构 DB-09 漏列该字段，按 AGENTS.md 第 7 节补齐（新增列可空/带默认值，向后兼容）。
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "trade_order",
        sa.Column("extend_count", sa.Integer(), nullable=False, server_default="0", comment="顺延次数"),
    )


def downgrade() -> None:
    op.drop_column("trade_order", "extend_count")
