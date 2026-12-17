"""交易评价（API-ORDER-05，P1）：订单完成后 7 天内、双方各评一次、1—5 星。"""

from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BizError
from app.core.response import ErrorCode
from app.core.timeutil import to_iso_z, utcnow
from app.models.order import OrderStatus, TradeOrder
from app.models.review import Review
from app.models.user import User
from app.services import dict as dict_service
from app.services import notification as notification_service

REVIEW_WINDOW_DAYS = 7
MIN_CONTENT = 5


def summary_for_users(db: Session, user_ids: list[int]) -> dict[int, dict[str, Any]]:
    """个人主页信用区：评价数、平均分。"""
    if not user_ids:
        return {}
    rows = db.execute(
        select(Review.to_user, func.count(Review.id), func.avg(Review.score))
        .where(Review.to_user.in_(user_ids))
        .group_by(Review.to_user)
    ).all()
    return {
        row[0]: {"review_count": int(row[1]), "avg_score": round(float(row[2]), 1) if row[2] is not None else None}
        for row in rows
    }


def mine_for_order(db: Session, user: User, order_id: int) -> dict[str, Any] | None:
    row = db.scalars(
        select(Review).where(Review.order_id == order_id, Review.from_user == user.id)
    ).first()
    if row is None:
        return None
    return {
        "id": row.id,
        "score": row.score,
        "content": row.content,
        "created_at": to_iso_z(row.created_at),
    }


def create(db: Session, user: User, order_id: int, payload: Any) -> dict[str, Any]:
    """评价：仅已完成订单，双方各一次，超出 7 天不可评价（FR-05-05 / P1）。"""
    order = db.get(TradeOrder, order_id)
    if order is None:
        raise BizError(ErrorCode.NOT_FOUND, "订单不存在")
    if user.id == order.buyer_id:
        to_user = order.seller_id
    elif user.id == order.seller_id:
        to_user = order.buyer_id
    else:
        raise BizError(ErrorCode.FORBIDDEN, "只能评价与自己相关的订单")
    if order.status != OrderStatus.COMPLETED or order.completed_at is None:
        raise BizError(ErrorCode.STATE_CONFLICT, "订单完成后才可评价")

    deadline = order.completed_at + timedelta(days=REVIEW_WINDOW_DAYS)
    if utcnow() > deadline:
        raise BizError(ErrorCode.VALIDATION, "订单完成超过 7 天，无法评价")

    score = int(payload.score)
    if not 1 <= score <= 5:
        raise BizError(ErrorCode.BAD_REQUEST, "评分需为 1—5 星")
    content = (payload.content or "").strip()
    if content and len(content) < MIN_CONTENT:
        raise BizError(ErrorCode.BAD_REQUEST, f"评价内容至少 {MIN_CONTENT} 字")
    if len(content) > 500:
        raise BizError(ErrorCode.BAD_REQUEST, "评价内容不能超过 500 字")
    dict_service.enforce_text(db, content)

    row = Review(
        order_id=order.id,
        from_user=user.id,
        to_user=to_user,
        score=score,
        content=content or None,
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise BizError(ErrorCode.DUPLICATE, "你已评价过该订单") from exc
    db.refresh(row)

    notification_service.push(
        db,
        to_user,
        "review_received",
        "你收到一条交易评价",
        f"{user.nickname} 给出 {score} 星评价",
        ref_type="order",
        ref_id=order.id,
    )
    db.commit()
    return {"ok": True, "review": mine_for_order(db, user, order.id)}
