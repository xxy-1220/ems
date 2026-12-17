"""数据看板（API-STAT-01/02）：核心指标、趋势、校区对比与明细导出。

口径（FR-09-01 / 架构 8.3）：
- 成交量与成交额只统计 status=COMPLETED 的订单，金额取 deal_price 而非标价
- 失物找回率 = 范围内发布的失物/招领中已归还数 ÷ 发布数
- 认领成功率 = 范围内认领申请通过数 ÷ 申请数
- 无数据返回 0，不返回空白（FR-09-01 异常与空态）
"""

import csv
import io
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import BizError
from app.core.response import ErrorCode
from app.core.timeutil import to_iso_z, utcnow
from app.models.claim import ClaimApplication, ClaimStatus
from app.models.item import Item, ItemStatus, ItemType
from app.models.order import OrderStatus, TradeOrder
from app.models.reference import Campus, Category
from app.models.report import Report, ReportStatus

EXPORT_LIMIT = 50000


def _parse_datetime(raw: str | None, *, default: datetime) -> datetime:
    if not raw:
        return default
    try:
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise BizError(ErrorCode.BAD_REQUEST, "时间格式需为 ISO 8601") from exc
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


def range_of(date_from: str | None, date_to: str | None) -> tuple[datetime, datetime]:
    end = _parse_datetime(date_to, default=utcnow() + timedelta(days=1))
    start = _parse_datetime(date_from, default=end - timedelta(days=30))
    if start >= end:
        raise BizError(ErrorCode.BAD_REQUEST, "开始时间需早于结束时间")
    return start, end


def _items_in(db: Session, start: datetime, end: datetime, campus_id: int | None) -> list[Item]:
    conditions: list[Any] = [Item.created_at >= start, Item.created_at < end, Item.deleted_at.is_(None)]
    if campus_id is not None:
        conditions.append(Item.campus_id == campus_id)
    return list(db.scalars(select(Item).where(*conditions)).all())


def overview(db: Session, date_from: str | None, date_to: str | None, campus_id: int | None) -> dict[str, Any]:
    start, end = range_of(date_from, date_to)
    items = _items_in(db, start, end, campus_id)
    item_ids = [item.id for item in items]

    if campus_id is None:
        order_conditions: list[Any] = [
            TradeOrder.status == OrderStatus.COMPLETED,
            TradeOrder.completed_at >= start,
            TradeOrder.completed_at < end,
        ]
        orders = list(db.scalars(select(TradeOrder).where(*order_conditions)).all())
    else:
        scope_ids = set(item_ids) | set(
            db.scalars(select(Item.id).where(Item.campus_id == campus_id)).all()
        )
        orders = [
            order
            for order in db.scalars(
                select(TradeOrder).where(
                    TradeOrder.status == OrderStatus.COMPLETED,
                    TradeOrder.completed_at >= start,
                    TradeOrder.completed_at < end,
                )
            ).all()
            if order.item_id in scope_ids
        ]

    lost_items = [item for item in items if item.type in (ItemType.LOST, ItemType.FOUND)]
    recovered = [item for item in lost_items if item.status == ItemStatus.RETURNED]

    claim_conditions: list[Any] = [
        ClaimApplication.created_at >= start,
        ClaimApplication.created_at < end,
    ]
    if campus_id is not None:
        claim_conditions.append(ClaimApplication.item_id.in_(item_ids or [-1]))
    claim_total = db.scalar(select(func.count(ClaimApplication.id)).where(*claim_conditions)) or 0
    claim_approved = db.scalar(
        select(func.count(ClaimApplication.id)).where(
            *claim_conditions, ClaimApplication.status == ClaimStatus.APPROVED
        )
    ) or 0

    report_conditions: list[Any] = [Report.created_at >= start, Report.created_at < end]
    report_count = db.scalar(select(func.count(Report.id)).where(*report_conditions)) or 0
    handled = db.scalars(
        select(Report).where(
            *report_conditions,
            Report.handled_at.is_not(None),
            Report.status.in_([ReportStatus.RESOLVED, ReportStatus.REJECTED]),
        )
    ).all()
    avg_hours = (
        round(sum((row.handled_at - row.created_at).total_seconds() for row in handled) / len(handled) / 3600, 1)
        if handled
        else 0.0
    )

    trade_amount = sum((Decimal(order.deal_price or 0) for order in orders), Decimal("0"))
    cards = {
        "publish_count": len(items),
        "trade_count": len(orders),
        "trade_amount": str(trade_amount.quantize(Decimal("0.01"))),
        "lost_recovery_rate": round(len(recovered) / len(lost_items), 4) if lost_items else 0.0,
        "claim_success_rate": round(claim_approved / claim_total, 4) if claim_total else 0.0,
        "report_count": int(report_count),
        "avg_handle_hours": avg_hours,
    }

    # 趋势按自然日聚合，天数随筛选范围变化（上限 90 天）
    days = min((end - start).days or 1, 90)
    buckets: dict[str, dict[str, Any]] = {}
    for offset in range(days):
        day = (end - timedelta(days=days - offset)).date().isoformat()
        buckets[day] = {"date": day, "publish": 0, "trade": 0}
    for item in items:
        key = item.created_at.date().isoformat()
        if key in buckets:
            buckets[key]["publish"] += 1
    for order in orders:
        if order.completed_at is None:
            continue
        key = order.completed_at.date().isoformat()
        if key in buckets:
            buckets[key]["trade"] += 1

    campuses = {row.id: row.name for row in db.scalars(select(Campus).order_by(Campus.sort_order)).all()}
    publish_by_campus: dict[int, int] = {}
    for item in items:
        publish_by_campus[item.campus_id] = publish_by_campus.get(item.campus_id, 0) + 1
    trade_by_campus: dict[int, int] = {}
    if orders:
        item_campus = {
            row.id: row.campus_id
            for row in db.scalars(
                select(Item).where(Item.id.in_({order.item_id for order in orders}))
            ).all()
        }
        for order in orders:
            key = item_campus.get(order.item_id)
            if key is not None:
                trade_by_campus[key] = trade_by_campus.get(key, 0) + 1

    campus_compare = [
        {
            "campus_id": cid,
            "campus_name": name,
            "publish": publish_by_campus.get(cid, 0),
            "trade": trade_by_campus.get(cid, 0),
        }
        for cid, name in campuses.items()
    ]
    return {
        "range": {"from": to_iso_z(start), "to": to_iso_z(end)},
        "cards": cards,
        "trend": list(buckets.values()),
        "campus_compare": campus_compare,
        "updated_at": to_iso_z(utcnow()),
        # 口径说明浮层文案（FR-09-01）
        "notes": "成交量与成交额仅统计已完成订单；成交额取成交价，不使用标价。",
    }


def export_csv(db: Session, export_type: str, date_from: str | None, date_to: str | None, campus_id: int | None) -> str:
    """API-STAT-02：按条件导出明细，上限 5 万行，超出提示缩小范围。"""
    start, end = range_of(date_from, date_to)
    token = export_type.strip().lower()
    if token not in ("items", "orders", "reports"):
        raise BizError(ErrorCode.BAD_REQUEST, "导出类型仅支持 items / orders / reports")

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    if token == "items":
        conditions: list[Any] = [Item.created_at >= start, Item.created_at < end, Item.deleted_at.is_(None)]
        if campus_id is not None:
            conditions.append(Item.campus_id == campus_id)
        total = db.scalar(select(func.count(Item.id)).where(*conditions)) or 0
        if total > EXPORT_LIMIT:
            raise BizError(ErrorCode.RATE_LIMITED, f"导出超过 {EXPORT_LIMIT} 行，请缩小时间范围")
        rows = db.scalars(select(Item).where(*conditions).order_by(Item.id)).all()
        categories = {row.id: row.name for row in db.scalars(select(Category)).all()}
        campuses = {row.id: row.name for row in db.scalars(select(Campus)).all()}
        writer.writerow(["编号", "业务号", "类型", "标题", "状态", "标价", "分类", "校区", "发布人", "创建时间"])
        for row in rows:
            writer.writerow(
                [
                    row.id,
                    row.item_no,
                    row.type.value,
                    row.title,
                    row.status.value,
                    row.price if row.price is not None else "",
                    categories.get(row.category_id, ""),
                    campuses.get(row.campus_id, ""),
                    row.publisher_id,
                    to_iso_z(row.created_at),
                ]
            )
    elif token == "orders":
        conditions = [
            TradeOrder.status == OrderStatus.COMPLETED,
            TradeOrder.completed_at >= start,
            TradeOrder.completed_at < end,
        ]
        orders = list(db.scalars(select(TradeOrder).where(*conditions).order_by(TradeOrder.id)).all())
        if campus_id is not None:
            scope = set(db.scalars(select(Item.id).where(Item.campus_id == campus_id)).all())
            orders = [order for order in orders if order.item_id in scope]
        if len(orders) > EXPORT_LIMIT:
            raise BizError(ErrorCode.RATE_LIMITED, f"导出超过 {EXPORT_LIMIT} 行，请缩小时间范围")
        writer.writerow(["订单号", "商品ID", "买家", "卖家", "标价", "成交价", "状态", "创建时间", "完成时间"])
        for row in orders:
            writer.writerow(
                [
                    row.order_no,
                    row.item_id,
                    row.buyer_id,
                    row.seller_id,
                    row.listed_price,
                    row.deal_price if row.deal_price is not None else "",
                    row.status.value,
                    to_iso_z(row.created_at),
                    to_iso_z(row.completed_at),
                ]
            )
    else:
        conditions = [Report.created_at >= start, Report.created_at < end]
        total = db.scalar(select(func.count(Report.id)).where(*conditions)) or 0
        if total > EXPORT_LIMIT:
            raise BizError(ErrorCode.RATE_LIMITED, f"导出超过 {EXPORT_LIMIT} 行，请缩小时间范围")
        rows = db.scalars(select(Report).where(*conditions).order_by(Report.id)).all()
        writer.writerow(["工单号", "对象类型", "对象ID", "原因", "状态", "处置动作", "创建时间", "处置时间"])
        for row in rows:
            writer.writerow(
                [
                    row.report_no,
                    row.target_type.value,
                    row.target_id,
                    row.reason_type.value,
                    row.status.value,
                    row.action_taken or "",
                    to_iso_z(row.created_at),
                    to_iso_z(row.handled_at),
                ]
            )
    return buffer.getvalue()
