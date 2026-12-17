"""收藏服务：切换收藏与我的收藏列表（PG-07 入口，ENT-15）。"""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BizError
from app.core.response import ErrorCode
from app.models.favorite import Favorite
from app.models.item import Item
from app.models.user import User
from app.services import item as item_service

# 只允许收藏对外可见的信息（草稿 / 待审不可见）
FAVORITE_STATUS: set[str] = {
    "PUBLISHED",
    "CLAIMING",
    "TO_HANDOVER",
    "RETURNED",
    "ON_SALE",
    "RESERVED",
    "SOLD",
}


def is_favorited(db: Session, user: User | None, item_id: int) -> bool:
    if user is None:
        return False
    return (
        db.scalar(select(Favorite.id).where(Favorite.user_id == user.id, Favorite.item_id == item_id).limit(1))
        is not None
    )


def count(db: Session, item_id: int) -> int:
    return int(db.scalar(select(func.count(Favorite.id)).where(Favorite.item_id == item_id)) or 0)


def toggle(db: Session, user: User, item_id: int) -> dict[str, Any]:
    item = db.get(Item, item_id)
    if item is None or item.deleted_at is not None:
        raise BizError(ErrorCode.NOT_FOUND, "信息不存在或已删除")
    if item.status.value not in FAVORITE_STATUS:
        raise BizError(ErrorCode.STATE_CONFLICT, "当前状态的信息不可收藏")

    row = db.scalars(select(Favorite).where(Favorite.user_id == user.id, Favorite.item_id == item_id)).first()
    if row is not None:
        db.delete(row)
        db.commit()
        return {"item_id": item_id, "favorited": False, "favorite_count": count(db, item_id)}

    db.add(Favorite(user_id=user.id, item_id=item_id))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise BizError(ErrorCode.DUPLICATE, "已收藏该信息") from exc
    return {"item_id": item_id, "favorited": True, "favorite_count": count(db, item_id)}


def mine(db: Session, user: User, page: int, page_size: int) -> dict[str, Any]:
    conditions = [Favorite.user_id == user.id]
    total = db.scalar(select(func.count(Favorite.id)).where(*conditions)) or 0
    rows = db.scalars(
        select(Favorite)
        .where(*conditions)
        .order_by(Favorite.created_at.desc(), Favorite.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    if not rows:
        return {"items": [], "total": total, "page": page, "page_size": page_size}
    item_ids = [row.item_id for row in rows]
    items = {
        row.id: row
        for row in db.scalars(
            select(Item).where(Item.id.in_(item_ids), Item.deleted_at.is_(None))
        ).all()
    }
    ordered = [items[item_id] for item_id in item_ids if item_id in items]
    return {
        "items": item_service.summaries(db, ordered),
        "total": total,
        "page": page,
        "page_size": page_size,
    }
