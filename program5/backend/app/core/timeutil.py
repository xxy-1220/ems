from datetime import UTC, datetime


def utcnow() -> datetime:
    """数据库统一存 UTC 的 naive DATETIME。"""
    return datetime.now(UTC).replace(tzinfo=None)


def to_iso_z(value: datetime | None) -> str | None:
    """接口输出 ISO 8601 带 Z，前端负责本地化（AGENTS.md 第 6 节）。"""
    if value is None:
        return None
    return value.replace(tzinfo=UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
