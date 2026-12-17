"""站内信服务（API-MSG-01/02）：关键节点写入、列表、已读。

写入约定（架构 8.3）：业务事务提交前调用 push，只 add 不 commit；
同一用户同一事件同一对象只推一次，避免重复打扰（FR-06-02）。
"""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy import update as sa_update
from sqlalchemy.orm import Session

from app.core.errors import BizError
from app.core.response import ErrorCode
from app.core.timeutil import to_iso_z, utcnow
from app.models.notification import Notification, NotificationType
from app.models.user import User

# 通知跳转目标：失效时前端展示「内容已不可用」（PG-10）
LINK_BY_REF: dict[str, str] = {
    "item": "/items/{id}",
    "claim": "/my/claims",
    "bid": "/my/orders",
    "order": "/my/orders",
    "report": "/notifications",
}


def push(
    db: Session,
    user_id: int,
    event: str,
    title: str,
    body: str | None = None,
    *,
    ref_type: str | None = None,
    ref_id: int | None = None,
    notify_type: NotificationType = NotificationType.BUSINESS,
) -> Notification | None:
    """写一条站内信；已存在同事件同对象则跳过（不提交事务，由调用方统一 commit）。"""
    for pending in db.new:
        if (
            isinstance(pending, Notification)
            and pending.user_id == user_id
            and pending.event == event
            and pending.ref_type == ref_type
            and pending.ref_id == ref_id
        ):
            return None
    exists = db.scalar(
        select(Notification.id)
        .where(
            Notification.user_id == user_id,
            Notification.event == event,
            Notification.ref_type == ref_type,
            Notification.ref_id == ref_id,
        )
        .limit(1)
    )
    if exists is not None:
        return None
    row = Notification(
        user_id=user_id,
        type=notify_type,
        event=event,
        title=title,
        body=body,
        ref_type=ref_type,
        ref_id=ref_id,
    )
    db.add(row)
    return row


def unread_count(db: Session, user: User) -> int:
    return int(
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == user.id, Notification.read_at.is_(None)
            )
        )
        or 0
    )


def _link(ref_type: str | None, ref_id: int | None) -> str | None:
    template = LINK_BY_REF.get(ref_type or "")
    if template is None:
        return None
    return template.format(id=ref_id)


def _card(row: Notification) -> dict[str, Any]:
    return {
        "id": row.id,
        "type": row.type.value,
        "event": row.event,
        "title": row.title,
        "body": row.body,
        "ref_type": row.ref_type,
        "ref_id": row.ref_id,
        "link": _link(row.ref_type, row.ref_id),
        "read": row.read_at is not None,
        "read_at": to_iso_z(row.read_at),
        "created_at": to_iso_z(row.created_at),
    }


def list_for_user(
    db: Session, user: User, type_filter: str | None, page: int, page_size: int
) -> dict[str, Any]:
    """API-MSG-01：默认全部；type=BUSINESS / SYSTEM 分类展示，单页 20 条。"""
    conditions = [Notification.user_id == user.id]
    if type_filter:
        token = type_filter.strip().upper()
        try:
            conditions.append(Notification.type == NotificationType(token))
        except ValueError as exc:
            raise BizError(ErrorCode.BAD_REQUEST, f"未知的通知类型：{token}") from exc
    total = db.scalar(select(func.count(Notification.id)).where(*conditions)) or 0
    rows = db.scalars(
        select(Notification)
        .where(*conditions)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {
        "items": [_card(row) for row in rows],
        "unread": unread_count(db, user),
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def mark_read(db: Session, user: User, ids: list[int]) -> dict[str, Any]:
    """API-MSG-02：单条或批量已读，只影响自己的通知。"""
    if not ids:
        raise BizError(ErrorCode.BAD_REQUEST, "请选择要标记已读的通知")
    db.execute(
        sa_update(Notification)
        .where(
            Notification.user_id == user.id,
            Notification.id.in_(ids),
            Notification.read_at.is_(None),
        )
        .values(read_at=utcnow(), updated_at=utcnow())
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return {"unread": unread_count(db, user)}


def mark_all_read(db: Session, user: User) -> dict[str, Any]:
    db.execute(
        sa_update(Notification)
        .where(Notification.user_id == user.id, Notification.read_at.is_(None))
        .values(read_at=utcnow(), updated_at=utcnow())
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return {"unread": 0}


def summary(db: Session, user: User | None) -> int:
    """未读数：前端顶部铃铛角标。"""
    return unread_count(db, user) if user is not None else 0
