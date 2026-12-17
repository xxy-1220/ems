"""管理端服务（API-ADMIN-01/02/03/06）：待审工作台、用户处置、审计日志。

约定：所有写操作都要留下 audit_log（FR-08-03），
状态流转走 item_service.change_status，影响行数为 0 抛 40901。
"""

import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.crypto import encrypt_phone, phone_tail
from app.core.errors import BizError
from app.core.response import ErrorCode
from app.core.security import hash_password
from app.core.timeutil import to_iso_z, utcnow
from app.models.audit import AuditLog
from app.models.item import Item, ItemStatus, ItemStatusLog, ItemType
from app.models.order import OrderStatus, TradeOrder
from app.models.reference import Campus, Category
from app.models.report import Report, ReportStatus
from app.models.user import User, UserRole, UserStatus
from app.models.violation import UserViolation
from app.services import dict as dict_service
from app.services import item as item_service
from app.services import notification as notification_service

# 驳回原因模板（PG-13 / AC-08-01：原因必选）
REJECT_REASONS: dict[str, str] = {
    "FAKE": "虚假信息",
    "BANNED": "违禁物品",
    "MISMATCH": "描述不符",
    "IMAGE": "图片违规",
    "OTHER": "其他",
}
_PHONE = re.compile(r"1[3-9]\d{9}")
_STATUS_VALUES = {status.value for status in UserStatus}


def audit(
    db: Session,
    operator: User,
    action: str,
    target_type: str | None,
    target_id: int | None,
    before: dict | None = None,
    after: dict | None = None,
) -> None:
    """只追加不修改；调用方负责 commit。"""
    db.add(
        AuditLog(
            operator_id=operator.id,
            action=action,
            target_type=target_type,
            target_id=target_id,
            before=before,
            after=after,
        )
    )


def _pending_stats(db: Session) -> dict[str, int]:
    pending = db.scalar(
        select(func.count(Item.id)).where(Item.status == ItemStatus.PENDING, Item.deleted_at.is_(None))
    ) or 0
    today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    approved = db.scalar(
        select(func.count(ItemStatusLog.id)).where(
            ItemStatusLog.to_status.in_([ItemStatus.PUBLISHED, ItemStatus.ON_SALE]),
            ItemStatusLog.source == "admin",
            ItemStatusLog.created_at >= today,
        )
    ) or 0
    rejected = db.scalar(
        select(func.count(ItemStatusLog.id)).where(
            ItemStatusLog.to_status == ItemStatus.REJECTED,
            ItemStatusLog.source == "admin",
            ItemStatusLog.created_at >= today,
        )
    ) or 0
    return {"pending": int(pending), "today_approved": int(approved), "today_rejected": int(rejected)}


def pending_items(
    db: Session, item_type: str | None, keyword: str | None, page: int, page_size: int
) -> dict[str, Any]:
    """API-ADMIN-01：按提交时间正序排队，命中敏感词的条目带红标。"""
    conditions: list[Any] = [Item.status == ItemStatus.PENDING, Item.deleted_at.is_(None)]
    if item_type:
        try:
            conditions.append(Item.type == ItemType(item_type.strip().upper()))
        except ValueError as exc:
            raise BizError(ErrorCode.BAD_REQUEST, "未知的信息类型") from exc
    if keyword and keyword.strip():
        conditions.append(Item.title.like(f"%{keyword.strip()}%"))

    total = db.scalar(select(func.count(Item.id)).where(*conditions)) or 0
    rows = db.scalars(
        select(Item)
        .where(*conditions)
        .order_by(Item.created_at.asc(), Item.id.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    summaries = {card["id"]: card for card in item_service.summaries(db, list(rows))}
    images = item_service._images_of(db, [row.id for row in rows])
    publishers = {
        row.id: row
        for row in db.scalars(select(User).where(User.id.in_({item.publisher_id for item in rows}))).all()
    } if rows else {}

    items: list[dict[str, Any]] = []
    for row in rows:
        publisher = publishers.get(row.publisher_id)
        items.append(
            {
                **summaries.get(row.id, {}),
                "description": row.description,
                "happened_at": to_iso_z(row.happened_at),
                "submitted_at": to_iso_z(row.published_at or row.created_at),
                "images": [
                    {"url": image.url, "width": image.width, "height": image.height, "sort": image.sort}
                    for image in images.get(row.id, [])
                ],
                "publisher": {
                    "id": publisher.id,
                    "nickname": publisher.nickname,
                    "college": publisher.college,
                    "violation_count": publisher.violation_count,
                }
                if publisher
                else None,
                "sensitive_hits": dict_service.sensitive_hits(db, f"{row.title}\n{row.description}"),
            }
        )
    return {"items": items, "total": total, "page": page, "page_size": page_size, "stats": _pending_stats(db)}


def review_item(
    db: Session,
    operator: User,
    item_id: int,
    action: str,
    reason_code: str | None,
    note: str | None,
) -> dict[str, Any]:
    """API-ADMIN-02：通过或驳回；驳回必须选原因模板（AC-08-01）。"""
    item = db.get(Item, item_id)
    if item is None or item.deleted_at is not None:
        raise BizError(ErrorCode.NOT_FOUND, "信息不存在或已删除")
    if item.status != ItemStatus.PENDING:
        raise BizError(ErrorCode.STATE_CONFLICT, "该内容已被其他审核员处理")

    before = {"status": item.status.value}
    if action == "approve":
        target = ItemStatus.ON_SALE if item.type == ItemType.SALE else ItemStatus.PUBLISHED
        item_service.change_status(
            db,
            item,
            target,
            operator.id,
            remark=(note or "").strip() or "审核通过",
            source="admin",
            extra={"published_at": utcnow()},
        )
        notification_service.push(
            db,
            item.publisher_id,
            "item_approved",
            "发布审核已通过",
            f"你的信息《{item.title}》已通过审核",
            ref_type="item",
            ref_id=item.id,
        )
    elif action == "reject":
        code = (reason_code or "").strip().upper()
        if code not in REJECT_REASONS:
            raise BizError(ErrorCode.VALIDATION, "请选择驳回原因")
        extra_note = (note or "").strip()
        remark = REJECT_REASONS[code] if not extra_note else f"{REJECT_REASONS[code]}：{extra_note}"
        item_service.change_status(db, item, ItemStatus.REJECTED, operator.id, remark=remark, source="admin")
        notification_service.push(
            db,
            item.publisher_id,
            "item_rejected",
            "发布审核未通过",
            f"你的信息《{item.title}》被驳回：{remark}",
            ref_type="item",
            ref_id=item.id,
        )
    else:
        raise BizError(ErrorCode.BAD_REQUEST, "action 仅支持 approve / reject")

    audit(db, operator, f"item.{action}", "item", item.id, before, {"status": item.status.value})
    db.commit()
    db.refresh(item)
    return {"id": item.id, "status": item.status.value, "remark": (note or "").strip() or None}


def _mask_student_no(value: str) -> str:
    if len(value) <= 6:
        return value
    return f"{value[:4]}****{value[-2:]}"


def _user_card(db: Session, user: User, campus_name: str | None, publish_count: int, trade_count: int) -> dict[str, Any]:
    return {
        "id": user.id,
        "student_no": _mask_student_no(user.student_no),
        "nickname": user.nickname,
        "college": user.college,
        "grade": user.grade,
        "campus": {"id": user.campus_id, "name": campus_name},
        "phone_masked": f"***{user.phone_tail}",
        "violation_count": user.violation_count,
        "status": user.status.value,
        "role": user.role.value,
        "limited_until": to_iso_z(user.limited_until),
        "banned_until": to_iso_z(user.banned_until),
        "last_login_at": to_iso_z(user.last_login_at),
        "created_at": to_iso_z(user.created_at),
        "publish_count": publish_count,
        "trade_count": trade_count,
    }


def list_users(
    db: Session, keyword: str | None, status: str | None, sort: str | None, page: int, page_size: int
) -> dict[str, Any]:
    """API-ADMIN-03：按昵称 / 学号 / 学院检索，支持按违规次数排序。"""
    conditions: list[Any] = []
    if keyword and keyword.strip():
        token = f"%{keyword.strip()}%"
        conditions.append(
            or_(User.nickname.like(token), User.student_no.like(token), User.college.like(token))
        )
    if status:
        value = status.strip().upper()
        if value not in _STATUS_VALUES:
            raise BizError(ErrorCode.BAD_REQUEST, "未知的账号状态")
        conditions.append(User.status == UserStatus(value))

    total = db.scalar(select(func.count(User.id)).where(*conditions)) or 0
    order = (
        (User.violation_count.desc(), User.id.desc())
        if (sort or "").lower() == "violation"
        else (User.created_at.desc(), User.id.desc())
    )
    rows = db.scalars(
        select(User).where(*conditions).order_by(*order).offset((page - 1) * page_size).limit(page_size)
    ).all()
    if not rows:
        return {"items": [], "total": total, "page": page, "page_size": page_size}

    ids = [row.id for row in rows]
    campus_ids = {row.campus_id for row in rows}
    campuses = {
        row.id: row.name for row in db.scalars(select(Campus).where(Campus.id.in_(campus_ids))).all()
    }
    publish = dict(
        db.execute(
            select(Item.publisher_id, func.count(Item.id))
            .where(Item.publisher_id.in_(ids), Item.deleted_at.is_(None))
            .group_by(Item.publisher_id)
        ).all()
    )
    completed = db.execute(
        select(TradeOrder.buyer_id, TradeOrder.seller_id)
        .where(
            TradeOrder.status == OrderStatus.COMPLETED,
            or_(TradeOrder.buyer_id.in_(ids), TradeOrder.seller_id.in_(ids)),
        )
    ).all()
    trades: dict[int, int] = {}
    for buyer_id, seller_id in completed:
        if buyer_id in ids:
            trades[buyer_id] = trades.get(buyer_id, 0) + 1
        if seller_id in ids:
            trades[seller_id] = trades.get(seller_id, 0) + 1

    items = [
        _user_card(
            db,
            row,
            campuses.get(row.campus_id),
            int(publish.get(row.id, 0)),
            trades.get(row.id, 0),
        )
        for row in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def _initial_password() -> str:
    return f"Cs{secrets.randbelow(10**8):08d}"


def create_user(db: Session, operator: User, payload: Any) -> dict[str, Any]:
    """建账号：返回一次性初始密码，首次登录强制改密（AUTH-04 改由管理员开户）。"""
    student_no = payload.student_no.strip()
    if not 4 <= len(student_no) <= 20:
        raise BizError(ErrorCode.BAD_REQUEST, "学号需为 4—20 位")
    if db.scalar(select(User.id).where(User.student_no == student_no).limit(1)) is not None:
        raise BizError(ErrorCode.DUPLICATE, "该学号已注册")
    phone = payload.phone.strip()
    if not _PHONE.fullmatch(phone):
        raise BizError(ErrorCode.BAD_REQUEST, "手机号格式不正确")
    if db.scalar(select(User.id).where(User.phone == encrypt_phone(phone)).limit(1)) is not None:
        raise BizError(ErrorCode.DUPLICATE, "该手机号已被使用")

    campus = db.get(Campus, payload.campus_id)
    if campus is None or not campus.is_active:
        raise BizError(ErrorCode.BAD_REQUEST, "校区不存在或已停用")
    role = UserRole(payload.role) if payload.role else UserRole.USER
    password = _initial_password()
    user = User(
        student_no=student_no,
        password_hash=hash_password(password),
        must_change_pwd=True,
        nickname=payload.nickname.strip(),
        college=payload.college.strip(),
        grade=payload.grade.strip(),
        campus_id=campus.id,
        phone=encrypt_phone(phone),
        phone_tail=phone_tail(phone),
        role=role,
        status=UserStatus.ACTIVE,
    )
    db.add(user)
    audit(db, operator, "user.create", "user", None, None, {"student_no": student_no, "role": role.value})
    db.commit()
    db.refresh(user)
    return {"id": user.id, "student_no": user.student_no, "initial_password": password}


def _target_user(db: Session, actor: User, user_id: int) -> User:
    target = db.get(User, user_id)
    if target is None:
        raise BizError(ErrorCode.NOT_FOUND, "用户不存在")
    if target.id == actor.id:
        raise BizError(ErrorCode.BAD_REQUEST, "不能对自己执行该操作")
    return target


def ban_user(db: Session, operator: User, user_id: int, reason: str, until: datetime) -> dict[str, Any]:
    """封禁：理由与期限必填（FR-08-01），并写入违规记录。"""
    target = _target_user(db, operator, user_id)
    if target.status == UserStatus.BANNED:
        raise BizError(ErrorCode.STATE_CONFLICT, "该账号已处于封禁状态")
    value = (reason or "").strip()
    if not value:
        raise BizError(ErrorCode.BAD_REQUEST, "封禁必须填写理由")
    deadline = until.replace(tzinfo=None) if until.tzinfo is not None else until
    if deadline <= utcnow():
        raise BizError(ErrorCode.BAD_REQUEST, "封禁期限需晚于当前时间")

    before = {"status": target.status.value}
    target.status = UserStatus.BANNED
    target.banned_until = deadline
    target.limited_until = None
    target.violation_count += 1
    violation = UserViolation(
        user_id=target.id,
        type="ADMIN",
        action="BAN",
        reason=value,
        operator_id=operator.id,
        start_at=utcnow(),
        end_at=deadline,
    )
    db.add(violation)
    db.flush()
    notification_service.push(
        db,
        target.id,
        "account_banned",
        "账号已被封禁",
        f"原因：{value}，解除时间：{deadline:%Y-%m-%d %H:%M}",
        ref_type="user",
        ref_id=violation.id,
        notify_type=notification_service.NotificationType.SYSTEM,
    )
    audit(
        db,
        operator,
        "user.ban",
        "user",
        target.id,
        before,
        {"status": target.status.value, "until": to_iso_z(deadline), "reason": value},
    )
    db.commit()
    db.refresh(target)
    return {
        "id": target.id,
        "status": target.status.value,
        "banned_until": to_iso_z(target.banned_until),
        "violation_count": target.violation_count,
    }


def unban_user(db: Session, operator: User, user_id: int, reason: str) -> dict[str, Any]:
    target = _target_user(db, operator, user_id)
    if target.status == UserStatus.ACTIVE:
        raise BizError(ErrorCode.STATE_CONFLICT, "该账号未被封禁或限制")
    value = (reason or "").strip()
    if not value:
        raise BizError(ErrorCode.BAD_REQUEST, "解封必须填写理由")

    before = {"status": target.status.value}
    target.status = UserStatus.ACTIVE
    target.banned_until = None
    target.limited_until = None
    violation = UserViolation(
        user_id=target.id,
        type="ADMIN",
        action="UNBAN",
        reason=value,
        operator_id=operator.id,
        start_at=utcnow(),
        end_at=None,
    )
    db.add(violation)
    db.flush()
    notification_service.push(
        db,
        target.id,
        "account_unbanned",
        "账号已恢复正常",
        f"解封说明：{value}",
        ref_type="user",
        ref_id=violation.id,
        notify_type=notification_service.NotificationType.SYSTEM,
    )
    audit(db, operator, "user.unban", "user", target.id, before, {"status": target.status.value, "reason": value})
    db.commit()
    db.refresh(target)
    return {"id": target.id, "status": target.status.value}


def reset_password(db: Session, operator: User, user_id: int) -> dict[str, Any]:
    """重置为初始密码并强制改密（AUTH-04 关闭找回密码后由管理员承接）。"""
    target = db.get(User, user_id)
    if target is None:
        raise BizError(ErrorCode.NOT_FOUND, "用户不存在")
    password = _initial_password()
    target.password_hash = hash_password(password)
    target.must_change_pwd = True
    notification_service.push(
        db,
        target.id,
        "password_reset",
        "密码已被管理员重置",
        "请使用管理员提供的初始密码登录并立即修改",
        notify_type=notification_service.NotificationType.SYSTEM,
    )
    audit(db, operator, "user.reset_password", "user", target.id, None, {"must_change_pwd": True})
    db.commit()
    return {"id": target.id, "initial_password": password, "must_change_pwd": True}


def user_detail(db: Session, user_id: int) -> dict[str, Any]:
    """用户详情抽屉：发布、交易与违规记录（PG-15）。"""
    user = db.get(User, user_id)
    if user is None:
        raise BizError(ErrorCode.NOT_FOUND, "用户不存在")
    campus = db.get(Campus, user.campus_id)
    publish_count = int(
        db.scalar(
            select(func.count(Item.id)).where(Item.publisher_id == user.id, Item.deleted_at.is_(None))
        )
        or 0
    )
    trade_count = int(
        db.scalar(
            select(func.count(TradeOrder.id)).where(
                TradeOrder.status == OrderStatus.COMPLETED,
                or_(TradeOrder.buyer_id == user.id, TradeOrder.seller_id == user.id),
            )
        )
        or 0
    )
    violations = db.scalars(
        select(UserViolation)
        .where(UserViolation.user_id == user.id)
        .order_by(UserViolation.start_at.desc(), UserViolation.id.desc())
        .limit(20)
    ).all()
    items = db.scalars(
        select(Item)
        .where(Item.publisher_id == user.id, Item.deleted_at.is_(None))
        .order_by(Item.created_at.desc())
        .limit(10)
    ).all()
    return {
        **_user_card(db, user, campus.name if campus else None, publish_count, trade_count),
        "violations": [
            {
                "id": row.id,
                "type": row.type,
                "action": row.action,
                "reason": row.reason,
                "start_at": to_iso_z(row.start_at),
                "end_at": to_iso_z(row.end_at),
            }
            for row in violations
        ],
        "recent_items": item_service.summaries(db, list(items)),
    }


def audit_logs(
    db: Session,
    operator_id: int | None,
    date_from: datetime | None,
    date_to: datetime | None,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """API-ADMIN-06：按操作人与时间检索，日志只读。"""
    conditions: list[Any] = []
    if operator_id is not None:
        conditions.append(AuditLog.operator_id == operator_id)
    if date_from is not None:
        conditions.append(AuditLog.created_at >= _naive(date_from))
    if date_to is not None:
        conditions.append(AuditLog.created_at <= _naive(date_to))
    total = db.scalar(select(func.count(AuditLog.id)).where(*conditions)) or 0
    rows = db.scalars(
        select(AuditLog)
        .where(*conditions)
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    operators = {
        row.id: row.nickname
        for row in db.scalars(select(User).where(User.id.in_({a.operator_id for a in rows}))).all()
    } if rows else {}
    return {
        "items": [
            {
                "id": row.id,
                "operator_id": row.operator_id,
                "operator_name": operators.get(row.operator_id),
                "action": row.action,
                "target_type": row.target_type,
                "target_id": row.target_id,
                "before": row.before,
                "after": row.after,
                "created_at": to_iso_z(row.created_at),
            }
            for row in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def _naive(value: datetime) -> datetime:
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo is not None else value


def dashboard_stats(db: Session) -> dict[str, int]:
    """管理端概览角标：待审、待受理工单、今日新增用户。"""
    today = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        "pending_items": int(
            db.scalar(
                select(func.count(Item.id)).where(Item.status == ItemStatus.PENDING, Item.deleted_at.is_(None))
            )
            or 0
        ),
        "pending_reports": int(
            db.scalar(select(func.count(Report.id)).where(Report.status == ReportStatus.PENDING)) or 0
        ),
        "today_users": int(db.scalar(select(func.count(User.id)).where(User.created_at >= today)) or 0),
        "categories": int(db.scalar(select(func.count(Category.id))) or 0),
        "campuses": int(db.scalar(select(func.count(Campus.id))) or 0),
    }


def adjust_violation_expiry(db: Session) -> int:
    """FR-01-03 定时任务：处罚到期自动解除 LIMITED / BANNED。"""
    from sqlalchemy import update as sa_update

    now = utcnow()
    rows = db.scalars(
        select(User).where(
            User.status.in_([UserStatus.LIMITED, UserStatus.BANNED]),
            or_(
                (User.limited_until.is_not(None)) & (User.limited_until <= now),
                (User.banned_until.is_not(None)) & (User.banned_until <= now),
            ),
        )
    ).all()
    handled = 0
    for user in rows:
        expired = (user.limited_until is not None and user.limited_until <= now) or (
            user.banned_until is not None and user.banned_until <= now
        )
        if not expired:
            continue
        db.execute(
            sa_update(User)
            .where(User.id == user.id, User.status == user.status)
            .values(status=UserStatus.ACTIVE, limited_until=None, banned_until=None)
            .execution_options(synchronize_session=False)
        )
        notification_service.push(
            db,
            user.id,
            "penalty_expired",
            "账号处罚已到期",
            "你的账号已恢复正常，可继续发布与交易",
            ref_type=None,
            ref_id=user.id,
            notify_type=notification_service.NotificationType.SYSTEM,
        )
        handled += 1
    if handled:
        db.commit()
    return handled


def expire_items(db: Session) -> int:
    """BR-13 定时任务：到期信息置为 EXPIRED，并提醒 3 天内即将过期的发布者。"""
    now = utcnow()
    handled = 0
    rows = db.scalars(
        select(Item).where(
            Item.status.in_([ItemStatus.PUBLISHED, ItemStatus.ON_SALE]),
            Item.expire_at <= now,
            Item.deleted_at.is_(None),
        )
    ).all()
    for item in rows:
        try:
            item_service.change_status(
                db, item, ItemStatus.EXPIRED, None, remark="有效期到期自动过期", source="system"
            )
            notification_service.push(
                db,
                item.publisher_id,
                "item_expired",
                "信息已过期",
                f"《{item.title}》已到期自动下架，可重新发布",
                ref_type="item",
                ref_id=item.id,
                notify_type=notification_service.NotificationType.SYSTEM,
            )
            db.commit()
            handled += 1
        except BizError:
            db.rollback()

    soon = db.scalars(
        select(Item).where(
            Item.status.in_([ItemStatus.PUBLISHED, ItemStatus.ON_SALE]),
            Item.expire_at > now,
            Item.expire_at <= now + timedelta(days=3),
            Item.deleted_at.is_(None),
        )
    ).all()
    for item in soon:
        notification_service.push(
            db,
            item.publisher_id,
            "item_expiring",
            "信息即将到期",
            f"《{item.title}》将在 3 天内到期，可重新发布延续展示",
            ref_type="item",
            ref_id=item.id,
            notify_type=notification_service.NotificationType.SYSTEM,
        )
    db.commit()
    return handled
