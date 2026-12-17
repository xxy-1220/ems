"""检索服务（API-SEARCH-01）：关键词、多条件筛选、排序与计数。

只读服务：仅查询对外可见状态（item.VIEWABLE_STATUSES），不参与任何状态流转。
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from enum import Enum
from typing import Any

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import BizError
from app.core.response import ErrorCode
from app.core.timeutil import utcnow
from app.models.item import Item, ItemCondition, ItemStatus, ItemType
from app.models.reference import Campus, Category
from app.services import item as item_service

# 关键词与筛选参数的上限（FR-03-01：特殊字符与超长关键词截断、转义）
MAX_KEYWORD = 50
MAX_PRICE = Decimal("99999.99")
MAX_SPAN_DAYS = 365
DEFAULT_SORT = "latest"
TIME_RANGE_DAYS = {"3d": 3, "7d": 7, "30d": 30}
SORTS = {"latest", "expiring", "price_asc", "price_desc"}
PRICE_SORTS = {"price_asc", "price_desc"}

_ESCAPE_CHARS = str.maketrans({"\\": "\\\\", "%": "\\%", "_": "\\_"})


def _parse_enums(raw: str | None, enum_cls: type[Enum], label: str) -> list[Any]:
    values: list[Any] = []
    for part in (raw or "").split(","):
        token = part.strip()
        if not token:
            continue
        try:
            values.append(enum_cls(token.upper()))
        except ValueError as exc:
            raise BizError(ErrorCode.BAD_REQUEST, f"未知的{label}：{token}") from exc
    return values


def _parse_ids(raw: str | None, label: str) -> list[int]:
    values: list[int] = []
    for part in (raw or "").split(","):
        token = part.strip()
        if not token:
            continue
        if not token.isdigit() or int(token) < 1:
            raise BizError(ErrorCode.BAD_REQUEST, f"{label}不合法：{token}")
        values.append(int(token))
    return values


def _naive_utc(value: datetime | None) -> datetime | None:
    """入参可能是带时区的时间，统一按 UTC 的 naive 比较（与存储一致）。"""
    if value is None:
        return None
    if value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def _money(raw: Decimal | None, label: str) -> Decimal | None:
    if raw is None:
        return None
    value = Decimal(raw).quantize(Decimal("0.01"))
    if value != Decimal(raw):
        raise BizError(ErrorCode.BAD_REQUEST, f"{label}最多保留两位小数")
    if not Decimal("0") <= value <= MAX_PRICE:
        raise BizError(ErrorCode.BAD_REQUEST, f"{label}需在 0—99999.99 元之间")
    return value


def _keyword_clause(raw: str | None) -> ColumnElement[bool] | None:
    value = (raw or "").strip()[:MAX_KEYWORD]
    if not value:
        return None
    pattern = f"%{value.translate(_ESCAPE_CHARS)}%"
    # 标题、描述、地点三处模糊匹配（FR-03-01：物品名与地点名）
    return or_(
        Item.title.ilike(pattern, escape="\\"),
        Item.description.ilike(pattern, escape="\\"),
        Item.location_text.ilike(pattern, escape="\\"),
    )


def _time_clause(
    time_range: str | None,
    time_from: datetime | None,
    time_to: datetime | None,
) -> list[ColumnElement[bool]]:
    raw = (time_range or "").strip().lower()
    if not raw:
        return []
    if raw in TIME_RANGE_DAYS:
        return [Item.published_at >= utcnow() - timedelta(days=TIME_RANGE_DAYS[raw])]
    if raw != "custom":
        raise BizError(ErrorCode.BAD_REQUEST, f"未知的时间范围：{time_range}")
    start, end = _naive_utc(time_from), _naive_utc(time_to)
    if start is None or end is None:
        raise BizError(ErrorCode.BAD_REQUEST, "自定义时间范围需同时提供起止时间")
    if start > end:
        raise BizError(ErrorCode.BAD_REQUEST, "开始时间不能晚于结束时间")
    if end - start > timedelta(days=MAX_SPAN_DAYS):
        raise BizError(ErrorCode.BAD_REQUEST, f"自定义时间跨度不能超过 {MAX_SPAN_DAYS} 天")
    return [Item.published_at >= start, Item.published_at <= end]


def _order_by(sort: str) -> tuple[ColumnElement[Any], ...]:
    """排序字段白名单（架构 11.2：禁止拼接排序字段）。"""
    if sort == "price_asc":
        return (Item.price.is_(None), Item.price.asc(), Item.published_at.desc(), Item.id.desc())
    if sort == "price_desc":
        return (Item.price.is_(None), Item.price.desc(), Item.published_at.desc(), Item.id.desc())
    if sort == "expiring":
        return (Item.expire_at.asc(), Item.id.asc())
    return (Item.published_at.desc(), Item.id.desc())


def _facet_rows(
    db: Session,
    dims: dict[str, list[ColumnElement[bool]]],
    base: list[ColumnElement[bool]],
    dimension: str,
    column: Any,
) -> list[tuple[Any, int]]:
    """每个维度计数时排除自身条件，前端可显示「勾选这一项会有多少条」。"""
    clauses = base + [c for name, parts in dims.items() if name != dimension for c in parts]
    rows = db.execute(select(column, func.count(Item.id)).where(*clauses).group_by(column)).all()
    return [(row[0], int(row[1])) for row in rows]


def _enum_facet(rows: list[tuple[Any, int]], enum_cls: type[Enum]) -> list[dict[str, Any]]:
    counts = {value: count for value, count in rows}
    # 按枚举声明顺序输出，前端无需再排
    return [{"value": member.value, "count": counts[member]} for member in enum_cls if counts.get(member)]


def _named_facet(
    db: Session,
    model: Any,
    rows: list[tuple[Any, int]],
) -> list[dict[str, Any]]:
    ids = [row[0] for row in rows]
    names = {}
    if ids:
        names = {row[0]: row[1] for row in db.execute(select(model.id, model.name).where(model.id.in_(ids))).all()}
    return [
        {"id": item_id, "name": names.get(item_id), "count": count}
        for item_id, count in sorted(rows, key=lambda row: (-row[1], row[0]))
    ]


def items(
    db: Session,
    *,
    keyword: str | None = None,
    types: str | None = None,
    category_id: str | None = None,
    campus_id: int | None = None,
    time_range: str | None = None,
    time_from: datetime | None = None,
    time_to: datetime | None = None,
    price_min: Decimal | None = None,
    price_max: Decimal | None = None,
    condition: str | None = None,
    status: str | None = None,
    sort: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """API-SEARCH-01：公开检索，默认按发布时间倒序。"""
    type_values = _parse_enums(types, ItemType, "信息类型")
    category_ids = _parse_ids(category_id, "分类")
    condition_values = _parse_enums(condition, ItemCondition, "成色")
    status_values = _parse_enums(status, ItemStatus, "状态")
    if any(value not in item_service.VIEWABLE_STATUSES for value in status_values):
        raise BizError(ErrorCode.BAD_REQUEST, "仅支持筛选对外可见的信息状态")

    sort_value = (sort or DEFAULT_SORT).strip().lower()
    if sort_value not in SORTS:
        raise BizError(ErrorCode.BAD_REQUEST, f"未知的排序方式：{sort}")
    if sort_value in PRICE_SORTS and type_values and ItemType.SALE not in type_values:
        # 价格排序对失物招领无意义，静默回退默认排序（FR-03-03 不返回错误）
        sort_value = DEFAULT_SORT

    low, high = _money(price_min, "价格下限"), _money(price_max, "价格上限")
    if low is not None and high is not None and low > high:
        low, high = high, low  # FR-03-02：下限大于上限自动交换

    # 每个维度单独存一份条件，便于计算 facets 时排除自身
    dims: dict[str, list[ColumnElement[bool]]] = {}
    if status_values:
        dims["status"] = [Item.status.in_(status_values)]
    if type_values:
        dims["type"] = [Item.type.in_(type_values)]
    if category_ids:
        dims["category"] = [Item.category_id.in_(category_ids)]
    if campus_id is not None:
        dims["campus"] = [Item.campus_id == campus_id]
    if condition_values:
        dims["condition"] = [Item.item_condition.in_(condition_values)]
    time_parts = _time_clause(time_range, time_from, time_to)
    if time_parts:
        dims["time"] = time_parts
    price_parts = []
    if low is not None:
        price_parts.append(Item.price >= low)
    if high is not None:
        price_parts.append(Item.price <= high)
    if price_parts:
        dims["price"] = price_parts
    keyword_part = _keyword_clause(keyword)
    if keyword_part is not None:
        dims["keyword"] = [keyword_part]

    base: list[ColumnElement[bool]] = [
        Item.deleted_at.is_(None),
        Item.status.in_(list(item_service.VIEWABLE_STATUSES)),
    ]
    where = base + [clause for parts in dims.values() for clause in parts]

    total = db.scalar(select(func.count(Item.id)).where(*where)) or 0
    rows = db.scalars(
        select(Item)
        .where(*where)
        .order_by(*_order_by(sort_value))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    facets = {
        "type": _enum_facet(_facet_rows(db, dims, base, "type", Item.type), ItemType),
        "category": _named_facet(db, Category, _facet_rows(db, dims, base, "category", Item.category_id)),
        "campus": _named_facet(db, Campus, _facet_rows(db, dims, base, "campus", Item.campus_id)),
        "condition": _enum_facet(_facet_rows(db, dims, base, "condition", Item.item_condition), ItemCondition),
        "status": _enum_facet(_facet_rows(db, dims, base, "status", Item.status), ItemStatus),
    }

    return {
        "items": item_service.summaries(db, list(rows)),
        "total": total,
        "page": page,
        "page_size": page_size,
        "sort": sort_value,
        "facets": facets,
    }
