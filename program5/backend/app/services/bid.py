"""出价服务（API-BID-01~03）：提交/修改出价、出价列表、卖家确认成交。

状态约定（PRD 8.2 / BR-06 / BR-07 / BR-23）：
- 仅在售二手可出价；同一买家仅保留一条记录，再次出价视为修改并追加 trade_bid_log
- 卖家确认出价：bid → ACCEPTED，其余 ACTIVE → REJECTED，item → RESERVED，同时创建预订订单
- 选择非最高价成交须填写理由，理由写入 item_status_log 留痕
"""

import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy import update as sa_update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BizError
from app.core.response import ErrorCode
from app.core.timeutil import to_iso_z, utcnow
from app.models.bid import BidStatus, TradeBid, TradeBidLog
from app.models.item import Item, ItemStatus, ItemType
from app.models.order import OrderStatus, TradeOrder
from app.models.user import User, UserStatus
from app.services import item as item_service
from app.services import notification as notification_service

MIN_PRICE = Decimal("0.01")
MAX_PRICE = Decimal("99999")
MIN_MESSAGE_LENGTH = 5

_PHONE = re.compile(r"1[3-9]\d{9}")
_IM = re.compile(r"(qq|微信|weixin|wechat|vx|wx)\s*[:：]?\s*\d{5,}", re.IGNORECASE)
_URL = re.compile(r"https?://|www\.", re.IGNORECASE)


def _money(value: Decimal | None) -> str | None:
    return str(Decimal(value).quantize(MIN_PRICE)) if value is not None else None


def _mask_nickname(nickname: str) -> str:
    return f"{nickname[:1]}**" if nickname else "匿名用户"


def _price(raw: Decimal, item: Item) -> Decimal:
    """FR-05-01：金额 0.01—99999；未标记可议价时不得低于标价。"""
    amount = Decimal(raw).quantize(MIN_PRICE)
    if amount != Decimal(raw):
        raise BizError(ErrorCode.BAD_REQUEST, "出价金额最多保留两位小数")
    if not MIN_PRICE <= amount <= MAX_PRICE:
        raise BizError(ErrorCode.BAD_REQUEST, "出价金额需在 0.01—99999 元之间")
    if not item.negotiable and item.price is not None and amount < Decimal(item.price):
        raise BizError(ErrorCode.BAD_REQUEST, f"该商品不可议价，出价不得低于标价 ¥{_money(item.price)}")
    return amount


def _message(raw: str) -> str:
    value = raw.strip()
    if len(value) < MIN_MESSAGE_LENGTH:
        raise BizError(ErrorCode.BAD_REQUEST, f"留言至少 {MIN_MESSAGE_LENGTH} 字")
    if _PHONE.search(value) or _IM.search(value) or _URL.search(value):
        raise BizError(ErrorCode.BAD_REQUEST, "留言请勿填写手机号、社交账号或链接，改用站内沟通")
    return value


def _trade_at(raw: datetime) -> datetime:
    value = raw.astimezone(UTC).replace(tzinfo=None) if raw.tzinfo is not None else raw
    if value <= utcnow():
        raise BizError(ErrorCode.BAD_REQUEST, "期望交易时间需晚于当前时间")
    return value


def _bid_or_404(db: Session, bid_id: int) -> TradeBid:
    bid = db.get(TradeBid, bid_id)
    if bid is None:
        raise BizError(ErrorCode.NOT_FOUND, "出价不存在")
    return bid


def _sale_item(db: Session, item_id: int) -> Item:
    item = db.get(Item, item_id)
    if item is None or item.deleted_at is not None:
        raise BizError(ErrorCode.NOT_FOUND, "商品不存在或已删除")
    if item.type != ItemType.SALE:
        raise BizError(ErrorCode.BAD_REQUEST, "只有二手商品支持出价")
    return item


def _bid_update(db: Session, bid: TradeBid, values: dict[str, Any]) -> None:
    """乐观锁：UPDATE ... WHERE id=? AND status=? AND version=?（ADR-006）。"""
    payload = dict(values)
    payload["version"] = TradeBid.version + 1
    payload["updated_at"] = utcnow()
    result = db.execute(
        sa_update(TradeBid)
        .where(
            TradeBid.id == bid.id,
            TradeBid.status == bid.status,
            TradeBid.version == bid.version,
        )
        .values(**payload)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 0:
        db.rollback()
        raise BizError(ErrorCode.STATE_CONFLICT, "出价已被更新，请刷新后重试")


def _highest_bid(db: Session, item_id: int) -> TradeBid | None:
    """金额倒序、同价按提交时间先后（AGENTS.md 第 7 节）。"""
    return db.scalars(
        select(TradeBid)
        .where(TradeBid.item_id == item_id, TradeBid.status == BidStatus.ACTIVE)
        .order_by(TradeBid.bid_price.desc(), TradeBid.created_at.asc(), TradeBid.id.asc())
        .limit(1)
    ).first()


def _recompute_highest(db: Session, item_id: int) -> int | None:
    rows = db.scalars(
        select(TradeBid)
        .where(TradeBid.item_id == item_id, TradeBid.status == BidStatus.ACTIVE)
        .order_by(TradeBid.bid_price.desc(), TradeBid.created_at.asc(), TradeBid.id.asc())
    ).all()
    highest_id = rows[0].id if rows else None
    for row in rows:
        want = row.id == highest_id
        if bool(row.is_highest) != want:
            db.execute(
                sa_update(TradeBid)
                .where(TradeBid.id == row.id)
                .values(is_highest=want, version=TradeBid.version + 1, updated_at=utcnow())
                .execution_options(synchronize_session=False)
            )
    return highest_id


def _bid_card(
    bid: TradeBid,
    buyer: User | None,
    viewer: User | None,
    *,
    is_seller: bool,
    item_on_sale: bool,
) -> dict[str, Any]:
    reveal = is_seller or (viewer is not None and viewer.id == bid.buyer_id)
    caps: list[str] = []
    if is_seller and bid.status == BidStatus.ACTIVE and item_on_sale:
        caps.append("accept")
    return {
        "id": bid.id,
        "bid_price": _money(bid.bid_price),
        "message": bid.message if reveal else None,
        "trade_place": bid.trade_place if reveal else None,
        "trade_at": to_iso_z(bid.trade_at) if reveal else None,
        "status": bid.status.value,
        "is_highest": bid.is_highest,
        "created_at": to_iso_z(bid.created_at),
        "buyer": {
            "id": buyer.id,
            "nickname": buyer.nickname if reveal else _mask_nickname(buyer.nickname),
            "college": buyer.college if reveal else None,
            "avatar_url": buyer.avatar_url,
            "violation_count": buyer.violation_count if reveal else None,
        }
        if buyer
        else None,
        "capabilities": caps,
    }


def _summary(db: Session, item_id: int) -> dict[str, Any]:
    stats = item_service.bid_stats(db, [item_id]).get(item_id, {"bid_count": 0, "highest_price": None})
    return {"bid_count": stats["bid_count"], "highest_price": _money(stats["highest_price"])}


def submit(db: Session, user: User, item_id: int, payload: Any) -> dict[str, Any]:
    """API-BID-01：提交或修改出价；同一买家仅一条记录，历史写入 trade_bid_log。"""
    item = _sale_item(db, item_id)
    if user.status != UserStatus.ACTIVE:
        raise BizError(ErrorCode.ACCOUNT_RESTRICTED, "账号受限或封禁期间不可出价")
    if item.publisher_id == user.id:
        raise BizError(ErrorCode.BAD_REQUEST, "不能对自己发布的商品出价")
    if item.status != ItemStatus.ON_SALE:
        raise BizError(ErrorCode.STATE_CONFLICT, "商品当前不在售，无法出价")

    amount = _price(payload.bid_price, item)
    message = _message(payload.message)
    place = payload.trade_place.strip()
    if not 1 <= len(place) <= 100:
        raise BizError(ErrorCode.BAD_REQUEST, "期望交易地点需为 1—100 字")
    trade_at = _trade_at(payload.trade_at)

    existing = db.scalars(
        select(TradeBid).where(TradeBid.item_id == item.id, TradeBid.buyer_id == user.id)
    ).first()
    if existing is not None:
        if existing.status == BidStatus.ACCEPTED:
            raise BizError(ErrorCode.STATE_CONFLICT, "该出价已成交，无法修改")
        _bid_update(
            db,
            existing,
            {
                "bid_price": amount,
                "message": message,
                "trade_place": place,
                "trade_at": trade_at,
                "status": BidStatus.ACTIVE.value,
            },
        )
        bid_id = existing.id
    else:
        bid = TradeBid(
            item_id=item.id,
            buyer_id=user.id,
            bid_price=amount,
            message=message,
            trade_place=place,
            trade_at=trade_at,
            status=BidStatus.ACTIVE,
            is_highest=False,
        )
        db.add(bid)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise BizError(ErrorCode.DUPLICATE, "你已对该商品出价，请刷新后重试") from exc
        bid_id = bid.id

    db.add(TradeBidLog(bid_id=bid_id, item_id=item.id, buyer_id=user.id, bid_price=amount))
    _recompute_highest(db, item.id)
    if existing is None:
        notification_service.push(
            db,
            item.publisher_id,
            f"bid_received:{bid_id}",
            "收到新的出价",
            f"《{item.title}》收到新出价 ¥{_money(amount)}，请及时确认",
            ref_type="item",
            ref_id=item.id,
        )
    db.commit()
    bid = _bid_or_404(db, bid_id)
    db.refresh(bid)
    return {
        "bid": _bid_card(bid, user, user, is_seller=False, item_on_sale=True),
        "bid_summary": _summary(db, item.id),
    }


def list_for_item(
    db: Session,
    viewer: User | None,
    item_id: int,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """API-BID-02：公开出价列表，留言与交易约定仅卖家与本人可见。"""
    item = db.get(Item, item_id)
    if item is None or item.deleted_at is not None:
        raise BizError(ErrorCode.NOT_FOUND, "商品不存在或已删除")
    if item.type != ItemType.SALE:
        raise BizError(ErrorCode.BAD_REQUEST, "只有二手商品有出价列表")

    is_seller = viewer is not None and viewer.id == item.publisher_id
    on_sale = item.status == ItemStatus.ON_SALE
    conditions = [TradeBid.item_id == item.id, TradeBid.status != BidStatus.CANCELED]
    total = db.scalar(select(func.count(TradeBid.id)).where(*conditions)) or 0
    rows = db.scalars(
        select(TradeBid)
        .where(*conditions)
        .order_by(TradeBid.bid_price.desc(), TradeBid.created_at.asc(), TradeBid.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    buyers: dict[int, User] = {}
    if rows:
        buyers = {row.id: row for row in db.scalars(select(User).where(User.id.in_({b.buyer_id for b in rows}))).all()}
    summary = _summary(db, item.id)
    return {
        "items": [
            _bid_card(bid, buyers.get(bid.buyer_id), viewer, is_seller=is_seller, item_on_sale=on_sale)
            for bid in rows
        ],
        "highest_price": summary["highest_price"],
        "bid_count": summary["bid_count"],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def _next_order_no(db: Session) -> str:
    prefix = f"OD{utcnow():%Y%m%d}"
    last = db.scalar(select(func.max(TradeOrder.order_no)).where(TradeOrder.order_no.like(f"{prefix}%")))
    sequence = int(last[len(prefix) :]) + 1 if last else 1
    return f"{prefix}{sequence:04d}"


def _create_order(db: Session, item: Item, bid: TradeBid, *, extend_count: int = 0) -> TradeOrder:
    trade_price = Decimal(bid.bid_price)
    order = TradeOrder(
        order_no=_next_order_no(db),
        item_id=item.id,
        bid_id=bid.id,
        buyer_id=bid.buyer_id,
        seller_id=item.publisher_id,
        listed_price=item.price if item.price is not None else trade_price,
        deal_price=trade_price,
        trade_place=bid.trade_place,
        trade_at=bid.trade_at,
        status=OrderStatus.RESERVED,
        extend_count=extend_count,
    )
    db.add(order)
    return order


def _reserve(
    db: Session,
    item: Item,
    bid: TradeBid,
    operator_id: int | None,
    note: str | None,
    *,
    extend_count: int = 0,
    change_item: bool = True,
) -> TradeOrder:
    """确认出价核心：bid→ACCEPTED、其余 ACTIVE→REJECTED、item→RESERVED、建预订订单（不提交）。"""
    _bid_update(db, bid, {"status": BidStatus.ACCEPTED.value, "is_highest": True})
    db.execute(
        sa_update(TradeBid)
        .where(
            TradeBid.item_id == item.id,
            TradeBid.status == BidStatus.ACTIVE,
            TradeBid.id != bid.id,
        )
        .values(
            status=BidStatus.REJECTED.value,
            is_highest=False,
            version=TradeBid.version + 1,
            updated_at=utcnow(),
        )
        .execution_options(synchronize_session=False)
    )
    remark = f"确认出价成交：¥{_money(Decimal(bid.bid_price))}"
    if note:
        remark = f"{remark}（{note}）"
    if change_item:
        item_service.change_status(
            db,
            item,
            ItemStatus.RESERVED,
            operator_id,
            remark=remark,
            source="system" if operator_id is None else "user",
        )
    order = _create_order(db, item, bid, extend_count=extend_count)
    db.flush()
    notification_service.push(
        db,
        bid.buyer_id,
        f"bid_accepted:{bid.id}",
        "出价已被确认",
        f"《{item.title}》的卖家已确认你的出价 ¥{_money(Decimal(bid.bid_price))}，请约定交接并确认收货",
        ref_type="order",
        ref_id=order.id,
    )
    return order


def accept(db: Session, user: User, bid_id: int, reason: str | None) -> dict[str, Any]:
    """API-BID-03：卖家确认成交，商品转已预订并生成预订订单（BR-06 / BR-07 / BR-23）。"""
    bid = _bid_or_404(db, bid_id)
    item = db.get(Item, bid.item_id)
    if item is None or item.deleted_at is not None:
        raise BizError(ErrorCode.NOT_FOUND, "商品不存在或已删除")
    if item.publisher_id != user.id:
        raise BizError(ErrorCode.FORBIDDEN, "只有卖家可以确认成交")
    if item.status != ItemStatus.ON_SALE:
        raise BizError(ErrorCode.STATE_CONFLICT, "商品当前不在售，无法确认成交")
    if bid.status != BidStatus.ACTIVE:
        raise BizError(ErrorCode.STATE_CONFLICT, "该出价已失效，请刷新后查看")

    highest = _highest_bid(db, item.id)
    note: str | None = None
    remark_note: str | None = None
    if highest is None or highest.id != bid.id:
        note = (reason or "").strip()
        if not note:
            raise BizError(ErrorCode.BAD_REQUEST, "选择非最高价成交须填写理由")
        if len(note) > 200:
            raise BizError(ErrorCode.BAD_REQUEST, "理由不能超过 200 字")
        remark_note = f"非最高价，理由：{note}"

    try:
        order = _reserve(db, item, bid, user.id, remark_note)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise BizError(ErrorCode.DUPLICATE, "该商品已有有效预订，请刷新后查看") from exc

    db.refresh(bid)
    db.refresh(item)
    db.refresh(order)
    return {
        "bid_id": bid.id,
        "status": bid.status.value,
        "item_status": item.status.value,
        "order_id": order.id,
        "order_no": order.order_no,
        "deal_price": _money(order.deal_price),
        "reason": note,
    }


def accept_by_system(db: Session, item: Item, bid: TradeBid) -> TradeOrder:
    """BR-23 定时任务：卖家 48 小时未确认时按最高价自动预订。"""
    try:
        order = _reserve(db, item, bid, None, "卖家 48 小时未确认，系统按最高价自动预订")
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise BizError(ErrorCode.DUPLICATE, "该商品已有有效预订") from exc
    db.refresh(order)
    return order


def fallback_to_next(db: Session, item: Item, next_extend: int) -> TradeOrder | None:
    """BR-24 顺延：取次高出价创建新预订；超出上限或无可用出价时返回 None（不提交事务）。"""
    if next_extend > get_settings().bid_fallback_max_times:
        return None
    bid = db.scalars(
        select(TradeBid)
        .where(TradeBid.item_id == item.id, TradeBid.status == BidStatus.REJECTED)
        .order_by(TradeBid.bid_price.desc(), TradeBid.created_at.asc(), TradeBid.id.asc())
        .limit(1)
    ).first()
    if bid is None:
        return None
    _bid_update(db, bid, {"status": BidStatus.ACCEPTED.value, "is_highest": True})
    order = _create_order(db, item, bid, extend_count=next_extend)
    db.flush()
    notification_service.push(
        db,
        bid.buyer_id,
        f"bid_accepted:{bid.id}",
        "出价已被顺延确认",
        f"《{item.title}》的上一位买家取消，卖家订单顺延至你的出价 ¥{_money(Decimal(bid.bid_price))}",
        ref_type="order",
        ref_id=order.id,
    )
    return order


def _parse_statuses(raw: str | None) -> list[BidStatus]:
    values: list[BidStatus] = []
    for part in (raw or "").split(","):
        token = part.strip().upper()
        if not token:
            continue
        try:
            values.append(BidStatus(token))
        except ValueError as exc:
            raise BizError(ErrorCode.BAD_REQUEST, f"未知的出价状态：{token}") from exc
    return values


def mine(
    db: Session,
    user: User,
    statuses: str | None,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """PG-09 我的出价与订单：买家视角的出价进度与预订订单雏形。"""
    conditions = [TradeBid.buyer_id == user.id]
    values = _parse_statuses(statuses)
    if values:
        conditions.append(TradeBid.status.in_(values))
    total = db.scalar(select(func.count(TradeBid.id)).where(*conditions)) or 0
    rows = db.scalars(
        select(TradeBid)
        .where(*conditions)
        .order_by(TradeBid.created_at.desc(), TradeBid.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    if not rows:
        return {"items": [], "total": total, "page": page, "page_size": page_size}

    item_ids = {bid.item_id for bid in rows}
    items = {row.id: row for row in db.scalars(select(Item).where(Item.id.in_(item_ids))).all()}
    summaries = {card["id"]: card for card in item_service.summaries(db, list(items.values()))}
    orders = {
        row.bid_id: row
        for row in db.scalars(select(TradeOrder).where(TradeOrder.bid_id.in_({b.id for b in rows}))).all()
    }
    cards: list[dict[str, Any]] = []
    for bid in rows:
        order = orders.get(bid.id)
        cards.append(
            {
                "id": bid.id,
                "bid_price": _money(bid.bid_price),
                "message": bid.message,
                "trade_place": bid.trade_place,
                "trade_at": to_iso_z(bid.trade_at),
                "status": bid.status.value,
                "is_highest": bid.is_highest,
                "created_at": to_iso_z(bid.created_at),
                "item": summaries.get(bid.item_id),
                "order": {
                    "id": order.id,
                    "order_no": order.order_no,
                    "status": order.status.value,
                    "deal_price": _money(order.deal_price),
                    "trade_place": order.trade_place,
                    "trade_at": to_iso_z(order.trade_at),
                }
                if order is not None
                else None,
                "capabilities": [],
            }
        )
    return {"items": cards, "total": total, "page": page, "page_size": page_size}
