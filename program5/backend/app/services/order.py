"""订单服务（API-ORDER-01~04）：订单列表/详情、双确认、取消与顺延、定时任务。

状态约定（PRD 8.2 / BR-06 / BR-08 / BR-09 / BR-24）：
- 双方确认（买家 RECEIVE + 卖家 DELIVER）→ COMPLETED，商品 → SOLD，成交价取被确认的出价
- 取消：买家免理由、卖家必填理由，取消方计 1 次违约（BR-09）；随后顺延次高出价，最多 3 次，用尽回到在售
- 定时：预订 24 小时未推进自动取消并顺延；单方确认满 48 小时按单方确认结案
"""

from datetime import timedelta
from typing import Any, Literal

from sqlalchemy import func, or_, select
from sqlalchemy import update as sa_update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import decrypt_phone, mask_phone_tail
from app.core.errors import BizError
from app.core.response import ErrorCode
from app.core.timeutil import to_iso_z, utcnow
from app.models.bid import BidStatus, TradeBid
from app.models.claim import SettleMode
from app.models.item import Item, ItemStatus, ItemType
from app.models.order import OrderStatus, TradeOrder
from app.models.review import Review
from app.models.user import User, UserStatus
from app.services import bid as bid_service
from app.services import item as item_service
from app.services import notification as notification_service

RESERVATION_HOURS = 24
SINGLE_SETTLE_HOURS = 48
REVIEW_WINDOW_DAYS = 7
VIOLATION_LIMIT_DAYS = {3: 7, 5: 30}


def _order_or_404(db: Session, order_id: int) -> TradeOrder:
    order = db.get(TradeOrder, order_id)
    if order is None:
        raise BizError(ErrorCode.NOT_FOUND, "订单不存在")
    return order


def _item_of(db: Session, order: TradeOrder) -> Item:
    item = db.get(Item, order.item_id)
    if item is None or item.deleted_at is not None:
        raise BizError(ErrorCode.NOT_FOUND, "关联商品不存在或已删除")
    return item


def _order_update(db: Session, order: TradeOrder, values: dict[str, Any]) -> None:
    """乐观锁：UPDATE ... WHERE id=? AND status=? AND version=?（ADR-006）。"""
    payload = dict(values)
    payload["version"] = TradeOrder.version + 1
    payload["updated_at"] = utcnow()
    result = db.execute(
        sa_update(TradeOrder)
        .where(
            TradeOrder.id == order.id,
            TradeOrder.status == order.status,
            TradeOrder.version == order.version,
        )
        .values(**payload)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 0:
        db.rollback()
        raise BizError(ErrorCode.STATE_CONFLICT, "订单状态已变化，请刷新后重试")


def _role(order: TradeOrder, user: User) -> Literal["buyer", "seller"] | None:
    if order.buyer_id == user.id:
        return "buyer"
    if order.seller_id == user.id:
        return "seller"
    return None


def _person(user: User | None) -> dict[str, Any] | None:
    if user is None:
        return None
    return {
        "id": user.id,
        "nickname": user.nickname,
        "college": user.college,
        "violation_count": user.violation_count,
        # 订单已成交确认，对交易对方展示完整号码（AGENTS.md 第 6 节）
        "phone": decrypt_phone(user.phone),
        "phone_masked": mask_phone_tail(user.phone_tail),
    }


def _capabilities(order: TradeOrder, role: Literal["buyer", "seller"]) -> list[str]:
    caps: list[str] = []
    if order.status != OrderStatus.RESERVED:
        return caps
    if role == "buyer" and order.buyer_confirmed_at is None:
        caps.append("receive")
    if role == "seller" and order.seller_confirmed_at is None:
        caps.append("deliver")
    # 任一方已确认后取消需管理员介入（FR-05-04），故未确认时才给出取消入口
    if order.buyer_confirmed_at is None and order.seller_confirmed_at is None:
        caps.append("cancel")
    return caps


def _order_card(
    order: TradeOrder,
    item_summary: dict[str, Any] | None,
    counterpart: User | None,
    role: Literal["buyer", "seller"],
    my_review: dict[str, Any] | None = None,
) -> dict[str, Any]:
    can_review = (
        order.status == OrderStatus.COMPLETED
        and order.completed_at is not None
        and utcnow() <= order.completed_at + timedelta(days=REVIEW_WINDOW_DAYS)
    )
    return {
        "id": order.id,
        "order_no": order.order_no,
        "status": order.status.value,
        "role": role,
        "listed_price": str(order.listed_price),
        "deal_price": str(order.deal_price) if order.deal_price is not None else None,
        "trade_place": order.trade_place,
        "trade_at": to_iso_z(order.trade_at),
        "buyer_confirmed_at": to_iso_z(order.buyer_confirmed_at),
        "seller_confirmed_at": to_iso_z(order.seller_confirmed_at),
        "settle_mode": order.settle_mode.value if order.settle_mode else None,
        "canceled_by": order.canceled_by,
        "cancel_reason": order.cancel_reason,
        "completed_at": to_iso_z(order.completed_at),
        "created_at": to_iso_z(order.created_at),
        "extend_count": order.extend_count,
        # 24 小时未推进自动取消（BR-08），前端用于倒计时
        "expire_at": to_iso_z(order.created_at + timedelta(hours=RESERVATION_HOURS))
        if order.status == OrderStatus.RESERVED
        else None,
        "item": item_summary,
        "counterpart": _person(counterpart),
        "capabilities": _capabilities(order, role),
        "can_review": can_review and my_review is None,
        "my_review": my_review,
    }


def _parse_statuses(raw: str | None) -> list[OrderStatus]:
    values: list[OrderStatus] = []
    for part in (raw or "").split(","):
        token = part.strip().upper()
        if not token:
            continue
        try:
            values.append(OrderStatus(token))
        except ValueError as exc:
            raise BizError(ErrorCode.BAD_REQUEST, f"未知的订单状态：{token}") from exc
    return values


def _cards(db: Session, orders: list[TradeOrder], user: User) -> list[dict[str, Any]]:
    if not orders:
        return []
    items = {
        row.id: row
        for row in db.scalars(select(Item).where(Item.id.in_({o.item_id for o in orders}))).all()
    }
    summaries = {card["id"]: card for card in item_service.summaries(db, list(items.values()))}
    user_ids = {o.buyer_id for o in orders} | {o.seller_id for o in orders}
    users = {row.id: row for row in db.scalars(select(User).where(User.id.in_(user_ids))).all()}
    reviews = {
        row.order_id: {"score": row.score, "content": row.content, "created_at": to_iso_z(row.created_at)}
        for row in db.scalars(
            select(Review).where(
                Review.order_id.in_({o.id for o in orders}), Review.from_user == user.id
            )
        ).all()
    }
    cards: list[dict[str, Any]] = []
    for order in orders:
        role = _role(order, user)
        if role is None:
            continue
        counterpart_id = order.seller_id if role == "buyer" else order.buyer_id
        cards.append(
            _order_card(
                order,
                summaries.get(order.item_id),
                users.get(counterpart_id),
                role,
                reviews.get(order.id),
            )
        )
    return cards


def mine(
    db: Session,
    user: User,
    role: str | None,
    statuses: str | None,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """API-ORDER-01：我的订单，role 可选 buyer / seller，默认买卖双方都返回。"""
    scope = (role or "all").strip().lower()
    if scope not in ("all", "buyer", "seller"):
        raise BizError(ErrorCode.BAD_REQUEST, "role 仅支持 all / buyer / seller")
    conditions: list[Any] = []
    if scope == "buyer":
        conditions.append(TradeOrder.buyer_id == user.id)
    elif scope == "seller":
        conditions.append(TradeOrder.seller_id == user.id)
    else:
        conditions.append(or_(TradeOrder.buyer_id == user.id, TradeOrder.seller_id == user.id))
    values = _parse_statuses(statuses)
    if values:
        conditions.append(TradeOrder.status.in_(values))
    total = db.scalar(select(func.count(TradeOrder.id)).where(*conditions)) or 0
    rows = db.scalars(
        select(TradeOrder)
        .where(*conditions)
        .order_by(TradeOrder.created_at.desc(), TradeOrder.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": _cards(db, list(rows), user),
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def detail(db: Session, user: User, order_id: int) -> dict[str, Any]:
    """API-ORDER-02：订单详情，仅买卖双方可见（水平越权返回 40301）。"""
    order = _order_or_404(db, order_id)
    role = _role(order, user)
    if role is None:
        raise BizError(ErrorCode.FORBIDDEN, "只能查看与自己相关的订单")
    item = db.get(Item, order.item_id)
    summary = item_service.summaries(db, [item])[0] if item is not None else None
    counterpart = db.get(User, order.seller_id if role == "buyer" else order.buyer_id)
    review = db.scalars(
        select(Review).where(Review.order_id == order.id, Review.from_user == user.id)
    ).first()
    my_review = (
        {"score": review.score, "content": review.content, "created_at": to_iso_z(review.created_at)}
        if review is not None
        else None
    )
    return _order_card(order, summary, counterpart, role, my_review)


def _complete(db: Session, order: TradeOrder, item: Item, mode: SettleMode, operator_id: int | None) -> None:
    _order_update(
        db,
        order,
        {
            "status": OrderStatus.COMPLETED.value,
            "settle_mode": mode.value,
            "completed_at": utcnow(),
        },
    )
    label = "双方" if mode == SettleMode.BOTH else "单方"
    item_service.change_status(
        db,
        item,
        ItemStatus.SOLD,
        operator_id,
        remark=f"{label}确认完成交易，成交价 ¥{order.deal_price}",
        source="system" if operator_id is None else "user",
    )
    for user_id in (order.buyer_id, order.seller_id):
        notification_service.push(
            db,
            user_id,
            f"order_completed:{order.id}",
            "订单已完成",
            f"订单 {order.order_no} 已按{label}确认结案，成交价 ¥{order.deal_price}",
            ref_type="order",
            ref_id=order.id,
        )


def confirm(db: Session, user: User, order_id: int, action: str) -> dict[str, Any]:
    """API-ORDER-03：买家确认收货、卖家确认交付；双方完成即已售出（BR-06 / AC-05-05）。"""
    order = _order_or_404(db, order_id)
    role = _role(order, user)
    if role is None:
        raise BizError(ErrorCode.FORBIDDEN, "只能操作与自己相关的订单")
    if action == "RECEIVE" and role != "buyer":
        raise BizError(ErrorCode.FORBIDDEN, "只有买家可以确认收货")
    if action == "DELIVER" and role != "seller":
        raise BizError(ErrorCode.FORBIDDEN, "只有卖家可以确认交付")
    if order.status != OrderStatus.RESERVED:
        raise BizError(ErrorCode.STATE_CONFLICT, "当前订单状态不支持确认")

    item = _item_of(db, order)
    now = utcnow()
    buyer_at = order.buyer_confirmed_at
    seller_at = order.seller_confirmed_at
    if action == "RECEIVE":
        if buyer_at is not None:
            raise BizError(ErrorCode.STATE_CONFLICT, "已确认收货，请勿重复提交")
        buyer_at = now
    else:
        if seller_at is not None:
            raise BizError(ErrorCode.STATE_CONFLICT, "已确认交付，请勿重复提交")
        seller_at = now

    both = buyer_at is not None and seller_at is not None
    _order_update(
        db,
        order,
        {
            "buyer_confirmed_at": buyer_at,
            "seller_confirmed_at": seller_at,
            "status": OrderStatus.COMPLETED.value if both else OrderStatus.RESERVED.value,
            "settle_mode": SettleMode.BOTH.value if both else None,
            "completed_at": now if both else None,
        },
    )
    if both:
        item_service.change_status(
            db, item, ItemStatus.SOLD, user.id, remark=f"双方确认完成交易，成交价 ¥{order.deal_price}"
        )
    else:
        counter_id = order.seller_id if action == "RECEIVE" else order.buyer_id
        label = "买家已确认收货" if action == "RECEIVE" else "卖家已确认交付"
        notification_service.push(
            db,
            counter_id,
            f"order_confirm:{order.id}:{action}",
            "对方已完成确认",
            f"订单 {order.order_no}：{label}，请及时确认完成交易",
            ref_type="order",
            ref_id=order.id,
        )
    db.commit()
    db.refresh(order)
    db.refresh(item)
    return {
        "order_id": order.id,
        "status": order.status.value,
        "item_status": item.status.value,
        "settle_mode": order.settle_mode.value if order.settle_mode else None,
        "buyer_confirmed_at": to_iso_z(order.buyer_confirmed_at),
        "seller_confirmed_at": to_iso_z(order.seller_confirmed_at),
    }


def _add_violation(db: Session, user: User) -> int:
    """BR-09：累计 3 次限制交易 7 天，累计 5 次限制 30 天。"""
    user.violation_count += 1
    days = VIOLATION_LIMIT_DAYS.get(user.violation_count)
    if days is None and user.violation_count > 5:
        days = VIOLATION_LIMIT_DAYS[5]
    if days is not None and user.status == UserStatus.ACTIVE:
        user.status = UserStatus.LIMITED
        user.limited_until = utcnow() + timedelta(days=days)
    return user.violation_count


def _close(
    db: Session,
    order: TradeOrder,
    item: Item,
    *,
    actor_id: int | None,
    reason: str | None,
) -> dict[str, Any]:
    """取消预订：订单作废、出价作废、顺延次高价；无可用出价时商品回到在售（不提交事务）。"""
    _order_update(
        db,
        order,
        {
            "status": OrderStatus.CANCELED.value,
            "canceled_by": actor_id,
            "cancel_reason": reason,
        },
    )
    db.execute(
        sa_update(TradeBid)
        .where(TradeBid.id == order.bid_id)
        .values(
            status=BidStatus.CANCELED.value,
            is_highest=False,
            version=TradeBid.version + 1,
            updated_at=utcnow(),
        )
        .execution_options(synchronize_session=False)
    )
    for user_id in (order.buyer_id, order.seller_id):
        notification_service.push(
            db,
            user_id,
            f"order_canceled:{order.id}",
            "预订已取消",
            f"订单 {order.order_no} 已取消" + (f"：{reason}" if reason else ""),
            ref_type="order",
            ref_id=order.id,
        )
    next_order = bid_service.fallback_to_next(db, item, order.extend_count + 1)
    if next_order is None and item.status == ItemStatus.RESERVED:
        item_service.change_status(
            db,
            item,
            ItemStatus.ON_SALE,
            actor_id,
            remark=f"预订已取消（已顺延 {order.extend_count} 次），商品回到在售",
            source="system" if actor_id is None else "user",
        )
    return {
        "order_id": order.id,
        "status": OrderStatus.CANCELED.value,
        "item_status": item.status.value,
        "next_order_id": next_order.id if next_order else None,
        "next_order_no": next_order.order_no if next_order else None,
    }


def cancel(db: Session, user: User, order_id: int, reason: str | None) -> dict[str, Any]:
    """API-ORDER-04：买卖双方取消预订，买家免理由、卖家必填（FR-05-04）。"""
    order = _order_or_404(db, order_id)
    role = _role(order, user)
    if role is None:
        raise BizError(ErrorCode.FORBIDDEN, "只能操作与自己相关的订单")
    if order.status != OrderStatus.RESERVED:
        raise BizError(ErrorCode.STATE_CONFLICT, "只有已预订的订单可以取消")
    if order.buyer_confirmed_at is not None or order.seller_confirmed_at is not None:
        raise BizError(ErrorCode.STATE_CONFLICT, "已有确认记录，取消需管理员介入")

    value = (reason or "").strip()
    if role == "seller" and not value:
        raise BizError(ErrorCode.BAD_REQUEST, "卖家取消须填写理由")
    if len(value) > 200:
        raise BizError(ErrorCode.BAD_REQUEST, "取消理由不能超过 200 字")

    item = _item_of(db, order)
    violation_count = _add_violation(db, user)
    result = _close(db, order, item, actor_id=user.id, reason=value or None)
    try:
        db.commit()
    except BizError:
        raise
    db.refresh(order)
    db.refresh(item)
    return {
        **result,
        "item_status": item.status.value,
        "violation_count": violation_count,
    }


def release_expired_reservations(db: Session) -> int:
    """BR-08 / BR-24 定时任务：预订 24 小时未推进交付，按取消处理并顺延。"""
    deadline = utcnow() - timedelta(hours=RESERVATION_HOURS)
    rows = db.scalars(
        select(TradeOrder).where(
            TradeOrder.status == OrderStatus.RESERVED,
            TradeOrder.created_at <= deadline,
            TradeOrder.buyer_confirmed_at.is_(None),
            TradeOrder.seller_confirmed_at.is_(None),
        )
    ).all()
    handled = 0
    for order in rows:
        item = db.get(Item, order.item_id)
        if item is None or item.deleted_at is not None:
            continue
        try:
            _close(db, order, item, actor_id=None, reason="预订 24 小时未推进，系统自动取消")
            db.commit()
            handled += 1
        except BizError:
            db.rollback()
    return handled


def settle_single_confirm(db: Session) -> int:
    """AC-05-06 定时任务：单方确认满 48 小时按单方确认结案。"""
    deadline = utcnow() - timedelta(hours=SINGLE_SETTLE_HOURS)
    rows = db.scalars(
        select(TradeOrder).where(
            TradeOrder.status == OrderStatus.RESERVED,
            or_(
                TradeOrder.buyer_confirmed_at <= deadline,
                TradeOrder.seller_confirmed_at <= deadline,
            ),
        )
    ).all()
    handled = 0
    for order in rows:
        item = db.get(Item, order.item_id)
        if item is None or item.deleted_at is not None:
            continue
        try:
            _complete(db, order, item, SettleMode.SINGLE, None)
            db.commit()
            handled += 1
        except BizError:
            db.rollback()
    return handled


def auto_confirm_bids(db: Session) -> int:
    """BR-23 定时任务：卖家 48 小时未确认且存在出价，按最高价自动预订。"""
    settings = get_settings()
    deadline = utcnow() - timedelta(hours=settings.seller_confirm_hours)
    item_ids = db.scalars(
        select(TradeBid.item_id)
        .where(TradeBid.status == BidStatus.ACTIVE, TradeBid.created_at <= deadline)
        .distinct()
    ).all()
    handled = 0
    for item_id in item_ids:
        item = db.get(Item, item_id)
        if item is None or item.deleted_at is not None or item.type != ItemType.SALE:
            continue
        if item.status != ItemStatus.ON_SALE:
            continue
        highest = db.scalars(
            select(TradeBid)
            .where(TradeBid.item_id == item.id, TradeBid.status == BidStatus.ACTIVE)
            .order_by(TradeBid.bid_price.desc(), TradeBid.created_at.asc(), TradeBid.id.asc())
            .limit(1)
        ).first()
        if highest is None:
            continue
        try:
            bid_service.accept_by_system(db, item, highest)
            handled += 1
        except BizError:
            db.rollback()
    return handled
