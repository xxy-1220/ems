import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy import update as sa_update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BizError
from app.core.response import ErrorCode
from app.core.security import hash_answer
from app.core.timeutil import to_iso_z, utcnow
from app.models.bid import BidStatus, TradeBid
from app.models.claim import ClaimApplication, ClaimStatus
from app.models.favorite import Favorite
from app.models.item import Item, ItemImage, ItemStatus, ItemStatusLog, ItemType
from app.models.reference import Campus, Category
from app.models.report import Report, ReportTargetType
from app.models.user import User, UserRole
from app.schemas.item import ItemImageInput, ItemUpsertRequest
from app.services import dict as dict_service

MIN_PRICE = Decimal("0.01")
MAX_PRICE = Decimal("99999")
PUBLISH_DAILY_LIMIT = 10
MAX_IMAGES = 9

# 分类 scope：失物与招领共用 lost，二手用 trade
CATEGORY_SCOPE: dict[ItemType, str] = {ItemType.LOST: "lost", ItemType.FOUND: "lost", ItemType.SALE: "trade"}
TYPE_PREFIX: dict[ItemType, str] = {ItemType.LOST: "LF", ItemType.FOUND: "LF", ItemType.SALE: "TR"}

# 待审核与草稿不对外可见；终态只读（PRD 8.4）
HIDDEN_STATUSES = {ItemStatus.DRAFT, ItemStatus.PENDING, ItemStatus.REJECTED}
EDITABLE_STATUSES = {
    ItemStatus.DRAFT,
    ItemStatus.PENDING,
    ItemStatus.REJECTED,
    ItemStatus.PUBLISHED,
    ItemStatus.ON_SALE,
}
DELETABLE_STATUSES = {
    ItemStatus.DRAFT,
    ItemStatus.REJECTED,
    ItemStatus.EXPIRED,
    ItemStatus.CLOSED,
    ItemStatus.OFF_SHELF,
}
VIEWABLE_STATUSES = {
    ItemStatus.PUBLISHED,
    ItemStatus.CLAIMING,
    ItemStatus.TO_HANDOVER,
    ItemStatus.ON_SALE,
    ItemStatus.RESERVED,
    ItemStatus.SOLD,
}
# 编辑后必须重新审核的状态（PRD FR-02-04）
REVIEW_AFTER_EDIT = {ItemStatus.PUBLISHED, ItemStatus.ON_SALE}

_HAS_TEXT = re.compile(r"[0-9A-Za-z\u4e00-\u9fa5]")


def _days_for(item_type: ItemType) -> int:
    settings = get_settings()
    return settings.item_expire_days_lost if item_type in (ItemType.LOST, ItemType.FOUND) else settings.item_expire_days_trade


def _is_admin(user: User) -> bool:
    return user.role in (UserRole.AUDITOR, UserRole.ADMIN)


def _money(value: Decimal | None, label: str) -> Decimal | None:
    if value is None:
        return None
    amount = Decimal(value).quantize(MIN_PRICE)
    if amount != Decimal(value):
        raise BizError(ErrorCode.BAD_REQUEST, f"{label}最多保留两位小数")
    if not MIN_PRICE <= amount <= MAX_PRICE:
        raise BizError(ErrorCode.BAD_REQUEST, f"{label}需在 0.01—99999 元之间")
    return amount


def _happened_at(raw: datetime | None, item_type: ItemType) -> datetime:
    if raw is None:
        if item_type != ItemType.SALE:
            raise BizError(ErrorCode.BAD_REQUEST, "请填写丢失或拾得时间")
        # 二手没有「丢失时间」字段，DB-05 却要求 NOT NULL，用发布时间占位
        return utcnow()
    value = raw.astimezone(UTC).replace(tzinfo=None) if raw.tzinfo is not None else raw
    if value > utcnow() + timedelta(minutes=1):
        raise BizError(ErrorCode.BAD_REQUEST, "时间不能晚于当前时间")
    return value


def _title(raw: str) -> str:
    value = raw.strip()
    if not 4 <= len(value) <= 40:
        raise BizError(ErrorCode.BAD_REQUEST, "标题长度需为 4—40 字")
    if not _HAS_TEXT.search(value):
        raise BizError(ErrorCode.BAD_REQUEST, "标题不能只包含符号")
    return value


def _images(raw: list[ItemImageInput]) -> list[ItemImageInput]:
    if len(raw) > MAX_IMAGES:
        raise BizError(ErrorCode.BAD_REQUEST, f"最多上传 {MAX_IMAGES} 张图片")
    result: list[ItemImageInput] = []
    seen: set[str] = set()
    for image in raw:
        url = image.url.strip()
        if not url.startswith(("/uploads/", "http://", "https://")):
            raise BizError(ErrorCode.BAD_REQUEST, "图片地址不合法")
        if url in seen:
            continue
        seen.add(url)
        result.append(ItemImageInput(url=url, width=image.width, height=image.height))
    return result


def _category(db: Session, category_id: int, item_type: ItemType) -> Category:
    category = db.get(Category, category_id)
    if category is None or not category.is_active:
        raise BizError(ErrorCode.BAD_REQUEST, "所选分类不存在或已停用")
    if category.scope not in ("both", CATEGORY_SCOPE[item_type]):
        raise BizError(ErrorCode.BAD_REQUEST, "所选分类不适用于该信息类型")
    return category


def _campus(db: Session, campus_id: int) -> Campus:
    campus = db.get(Campus, campus_id)
    if campus is None or not campus.is_active:
        raise BizError(ErrorCode.BAD_REQUEST, "所选校区不存在或已停用")
    return campus


def _content_values(db: Session, payload: ItemUpsertRequest) -> dict[str, Any]:
    """把请求字段校验后转成列值；不修改 ORM 对象，便于条件更新。"""
    item_type = payload.type
    values: dict[str, Any] = {
        "title": _title(payload.title),
        "category_id": _category(db, payload.category_id, item_type).id,
        "campus_id": _campus(db, payload.campus_id).id,
        "location_text": payload.location_text.strip(),
        "happened_at": _happened_at(payload.happened_at, item_type),
        "description": payload.description.strip(),
    }
    if not 1 <= len(values["location_text"]) <= 50:
        raise BizError(ErrorCode.BAD_REQUEST, "地点长度需为 1—50 字")
    if not 10 <= len(values["description"]) <= 1000:
        raise BizError(ErrorCode.BAD_REQUEST, "描述长度需为 10—1000 字")
    # FR-08-04：高危敏感词直接拦截，中低危命中随待审列表返回给审核员
    dict_service.enforce_text(db, f"{values['title']}\n{values['description']}")

    if item_type == ItemType.SALE:
        if payload.price is None:
            raise BizError(ErrorCode.BAD_REQUEST, "二手商品必须填写标价")
        price = _money(payload.price, "标价")
        original = _money(payload.original_price, "原价")
        if original is not None:
            if price > original * 3:
                if not payload.confirm_high_price:
                    raise BizError(ErrorCode.BAD_REQUEST, "标价高于原价 3 倍，请确认后重新提交")
            elif original < price:
                raise BizError(ErrorCode.BAD_REQUEST, "原价不能低于标价")
        if payload.item_condition is None:
            raise BizError(ErrorCode.BAD_REQUEST, "请选择商品成色")
        values.update(
            price=price,
            original_price=original,
            item_condition=payload.item_condition,
            negotiable=payload.negotiable,
            verify_question=None,
            verify_answer_hash=None,
        )
    else:
        question = (payload.verify_question or "").strip() if item_type == ItemType.FOUND else ""
        answer = (payload.verify_answer or "").strip() if item_type == ItemType.FOUND else ""
        if question and not answer:
            raise BizError(ErrorCode.BAD_REQUEST, "设置验证问题时必须填写答案")
        if answer and not question:
            raise BizError(ErrorCode.BAD_REQUEST, "请先填写验证问题再填写答案")
        values.update(
            price=None,
            original_price=None,
            item_condition=None,
            negotiable=False,
            verify_question=question or None,
            verify_answer_hash=hash_answer(answer) if answer else None,
        )
    return values


def _next_item_no(db: Session, item_type: ItemType) -> str:
    prefix = f"{TYPE_PREFIX[item_type]}{utcnow():%Y%m%d}"
    last = db.scalar(select(func.max(Item.item_no)).where(Item.item_no.like(f"{prefix}%")))
    sequence = int(last[len(prefix) :]) + 1 if last else 1
    return f"{prefix}{sequence:04d}"


def _write_log(
    db: Session,
    item_id: int,
    from_status: ItemStatus | None,
    to_status: ItemStatus,
    operator_id: int | None,
    source: str = "user",
    remark: str | None = None,
) -> None:
    db.add(
        ItemStatusLog(
            item_id=item_id,
            from_status=from_status,
            to_status=to_status,
            operator_id=operator_id,
            source=source,
            remark=remark,
        )
    )


def _replace_images(db: Session, item_id: int, images: list[ItemImageInput]) -> None:
    db.execute(delete(ItemImage).where(ItemImage.item_id == item_id))
    for index, image in enumerate(images):
        db.add(
            ItemImage(item_id=item_id, url=image.url, sort=index, width=image.width, height=image.height)
        )


def _conditional_update(db: Session, item: Item, values: dict[str, Any], target: ItemStatus | None) -> bool:
    """乐观锁：影响行数为 0 即 40901（ADR-006）。"""
    payload = dict(values)
    if target is not None:
        payload["status"] = target
    payload["version"] = Item.version + 1
    payload["updated_at"] = utcnow()
    result = db.execute(
        sa_update(Item)
        .where(Item.id == item.id, Item.status == item.status, Item.version == item.version)
        .values(**payload)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 0:
        db.rollback()
        raise BizError(ErrorCode.STATE_CONFLICT)
    return target is not None and target != item.status


def _check_publish_limit(db: Session, user: User) -> None:
    since = utcnow() - timedelta(days=1)
    used = db.scalar(
        select(func.count(Item.id)).where(
            Item.publisher_id == user.id,
            Item.created_at >= since,
            Item.deleted_at.is_(None),
        )
    )
    if (used or 0) >= PUBLISH_DAILY_LIMIT:
        raise BizError(ErrorCode.RATE_LIMITED, f"发布已达每日上限（{PUBLISH_DAILY_LIMIT} 条），请稍后再试")


def _duplicate_hint(db: Session, item: Item) -> str | None:
    """BR-17 / AC-02-05：重复发布只提示不拦截。"""
    since = utcnow() - timedelta(hours=24)
    exists = db.scalar(
        select(Item.id)
        .where(
            Item.publisher_id == item.publisher_id,
            Item.title == item.title,
            Item.location_text == item.location_text,
            Item.created_at >= since,
            Item.id != item.id,
            Item.deleted_at.is_(None),
        )
        .limit(1)
    )
    if exists is None:
        return None
    return "24 小时内已发布过相同标题与地点的信息，请确认不是重复发布"


def _reject_reason(db: Session, item_id: int) -> str | None:
    return db.scalar(
        select(ItemStatusLog.remark)
        .where(ItemStatusLog.item_id == item_id, ItemStatusLog.to_status == ItemStatus.REJECTED)
        .order_by(ItemStatusLog.id.desc())
        .limit(1)
    )


def _names(db: Session, model: type[Any], ids: set[int]) -> dict[int, str]:
    if not ids:
        return {}
    rows = db.execute(select(model.id, model.name).where(model.id.in_(ids))).all()
    return {row[0]: row[1] for row in rows}


def _images_of(db: Session, item_ids: list[int]) -> dict[int, list[ItemImage]]:
    if not item_ids:
        return {}
    rows = db.scalars(
        select(ItemImage).where(ItemImage.item_id.in_(item_ids)).order_by(ItemImage.item_id, ItemImage.sort)
    ).all()
    grouped: dict[int, list[ItemImage]] = {}
    for row in rows:
        grouped.setdefault(row.item_id, []).append(row)
    return grouped


def _money_out(value: Decimal | None) -> str | None:
    return str(Decimal(value).quantize(MIN_PRICE)) if value is not None else None


def capabilities(item: Item, viewer: User | None) -> list[str]:
    """前端按 capabilities 渲染按钮，避免把状态机规则搬到前端。"""
    caps: list[str] = []
    is_owner = viewer is not None and viewer.id == item.publisher_id
    if is_owner:
        if item.status in EDITABLE_STATUSES:
            caps.append("edit")
        if item.status == ItemStatus.PENDING:
            caps.append("withdraw")
        if item.status == ItemStatus.ON_SALE:
            caps.append("offline")
        if item.status == ItemStatus.PUBLISHED and item.type != ItemType.SALE:
            caps.append("close")
        if item.status in (ItemStatus.CLAIMING, ItemStatus.TO_HANDOVER):
            caps.append("claims")
        if item.type == ItemType.SALE and item.status in (ItemStatus.ON_SALE, ItemStatus.RESERVED, ItemStatus.SOLD):
            caps.append("bids")
        if item.status in (ItemStatus.EXPIRED, ItemStatus.CLOSED, ItemStatus.OFF_SHELF):
            caps.append("repost")
        if item.status in DELETABLE_STATUSES:
            caps.append("delete")
    else:
        if item.status == ItemStatus.PUBLISHED and item.type != ItemType.SALE:
            caps.append("claim")
        if item.status == ItemStatus.ON_SALE and item.type == ItemType.SALE:
            caps.append("bid")
        if viewer is not None:
            caps.append("report")
    if viewer is not None and _is_admin(viewer) and item.status == ItemStatus.PENDING:
        caps.append("review")
    return caps


def _claim_counts(db: Session, item_ids: list[int]) -> dict[int, int]:
    """认领数：已撤回的不计入（列表卡片展示「N 人申请」）。"""
    if not item_ids:
        return {}
    rows = db.execute(
        select(ClaimApplication.item_id, func.count(ClaimApplication.id))
        .where(
            ClaimApplication.item_id.in_(item_ids),
            ClaimApplication.status != ClaimStatus.CANCELED,
        )
        .group_by(ClaimApplication.item_id)
    ).all()
    return {row[0]: int(row[1]) for row in rows}


def bid_stats(db: Session, item_ids: list[int]) -> dict[int, dict[str, Any]]:
    """出价数与最高价：已撤回出价不计入，最高价取在售中与已确认的出价。"""
    if not item_ids:
        return {}
    counts = dict(
        db.execute(
            select(TradeBid.item_id, func.count(TradeBid.id))
            .where(TradeBid.item_id.in_(item_ids), TradeBid.status != BidStatus.CANCELED)
            .group_by(TradeBid.item_id)
        ).all()
    )
    highest = dict(
        db.execute(
            select(TradeBid.item_id, func.max(TradeBid.bid_price))
            .where(
                TradeBid.item_id.in_(item_ids),
                TradeBid.status.in_([BidStatus.ACTIVE, BidStatus.ACCEPTED]),
            )
            .group_by(TradeBid.item_id)
        ).all()
    )
    return {
        item_id: {"bid_count": int(counts.get(item_id, 0)), "highest_price": highest.get(item_id)}
        for item_id in item_ids
    }


def _summary(
    item: Item,
    cover_url: str | None,
    category_name: str | None,
    campus_name: str | None,
    claim_count: int = 0,
    bid_count: int = 0,
) -> dict[str, Any]:
    return {
        "id": item.id,
        "item_no": item.item_no,
        "type": item.type.value,
        "title": item.title,
        "status": item.status.value,
        "category": {"id": item.category_id, "name": category_name},
        "campus": {"id": item.campus_id, "name": campus_name},
        "location_text": item.location_text,
        "price": _money_out(item.price),
        "original_price": _money_out(item.original_price),
        "item_condition": item.item_condition.value if item.item_condition else None,
        "cover_url": cover_url,
        "view_count": item.view_count,
        "expire_at": to_iso_z(item.expire_at),
        "published_at": to_iso_z(item.published_at),
        "created_at": to_iso_z(item.created_at),
        "claim_count": claim_count,
        "bid_count": bid_count,
    }


def summaries(db: Session, items: list[Item]) -> list[dict[str, Any]]:
    """列表卡片统一结构，检索模块复用（避免两套字段）。"""
    item_ids = [item.id for item in items]
    images = _images_of(db, item_ids)
    categories = _names(db, Category, {item.category_id for item in items})
    campuses = _names(db, Campus, {item.campus_id for item in items})
    claims = _claim_counts(db, item_ids)
    bids = bid_stats(db, item_ids)
    return [
        _summary(
            item,
            images[item.id][0].url if images.get(item.id) else None,
            categories.get(item.category_id),
            campuses.get(item.campus_id),
            claims.get(item.id, 0),
            bids.get(item.id, {}).get("bid_count", 0),
        )
        for item in items
    ]


def detail(db: Session, viewer: User | None, item_id: int) -> dict[str, Any]:
    item = db.get(Item, item_id)
    if item is None or item.deleted_at is not None:
        raise BizError(ErrorCode.NOT_FOUND, "信息不存在或已删除")
    is_owner = viewer is not None and viewer.id == item.publisher_id
    if item.status in HIDDEN_STATUSES and not (is_owner or (viewer is not None and _is_admin(viewer))):
        raise BizError(ErrorCode.NOT_FOUND, "信息不存在或暂不可见")

    if not is_owner and item.status in VIEWABLE_STATUSES:
        db.execute(
            sa_update(Item)
            .where(Item.id == item.id)
            .values(view_count=Item.view_count + 1)
            .execution_options(synchronize_session=False)
        )
        db.commit()
        db.refresh(item)

    images = _images_of(db, [item.id]).get(item.id, [])
    publisher = db.get(User, item.publisher_id)
    category = db.get(Category, item.category_id)
    campus = db.get(Campus, item.campus_id)
    stats = bid_stats(db, [item.id]).get(item.id, {"bid_count": 0, "highest_price": None})
    data = _summary(
        item,
        images[0].url if images else None,
        category.name if category else None,
        campus.name if campus else None,
        _claim_counts(db, [item.id]).get(item.id, 0),
        stats["bid_count"],
    )
    my_claim = None
    my_bid = None
    if viewer is not None and not is_owner:
        mine = db.scalar(
            select(ClaimApplication)
            .where(ClaimApplication.item_id == item.id, ClaimApplication.applicant_id == viewer.id)
            .order_by(ClaimApplication.id.desc())
            .limit(1)
        )
        if mine is not None:
            my_claim = {"id": mine.id, "status": mine.status.value, "created_at": to_iso_z(mine.created_at)}
        bid = db.scalars(
            select(TradeBid).where(TradeBid.item_id == item.id, TradeBid.buyer_id == viewer.id)
        ).first()
        if bid is not None:
            my_bid = {
                "id": bid.id,
                "bid_price": _money_out(bid.bid_price),
                "status": bid.status.value,
                "is_highest": bid.is_highest,
                "created_at": to_iso_z(bid.created_at),
            }
    favorite_count = int(
        db.scalar(select(func.count(Favorite.id)).where(Favorite.item_id == item.id)) or 0
    )
    favorited = False
    my_report = None
    if viewer is not None:
        favorited = (
            db.scalar(
                select(Favorite.id).where(Favorite.user_id == viewer.id, Favorite.item_id == item.id).limit(1)
            )
            is not None
        )
        latest_report = db.scalars(
            select(Report)
            .where(
                Report.reporter_id == viewer.id,
                Report.target_type == ReportTargetType.ITEM,
                Report.target_id == item.id,
            )
            .order_by(Report.id.desc())
            .limit(1)
        ).first()
        if latest_report is not None:
            my_report = {
                "report_no": latest_report.report_no,
                "status": latest_report.status.value,
                "created_at": to_iso_z(latest_report.created_at),
            }
    data.update(
        {
            "description": item.description,
            "happened_at": to_iso_z(item.happened_at),
            "negotiable": item.negotiable,
            "verify_question": item.verify_question,
            "close_reason": item.close_reason,
            "reject_reason": _reject_reason(db, item.id),
            "updated_at": to_iso_z(item.updated_at),
            "images": [
                {"url": image.url, "width": image.width, "height": image.height, "sort": image.sort}
                for image in images
            ],
            "publisher": {
                "id": publisher.id,
                "nickname": publisher.nickname,
                "college": publisher.college,
                "avatar_url": publisher.avatar_url,
                "violation_count": publisher.violation_count,
            }
            if publisher
            else None,
            "capabilities": capabilities(item, viewer),
            "my_claim": my_claim,
            "my_bid": my_bid,
            "favorited": favorited,
            "favorite_count": favorite_count,
            "my_report": my_report,
            "bid_summary": {"bid_count": stats["bid_count"], "highest_price": _money_out(stats["highest_price"])},
        }
    )
    return data


def create(db: Session, user: User, payload: ItemUpsertRequest) -> dict[str, Any]:
    """API-ITEM-01：创建草稿或直接提交审核。"""
    _check_publish_limit(db, user)
    values = _content_values(db, payload)
    images = _images(payload.images)
    target = ItemStatus.PENDING if payload.submit else ItemStatus.DRAFT
    values.update(
        type=payload.type,
        publisher_id=user.id,
        status=target,
        view_count=0,
        risk_flag=False,
        expire_at=utcnow() + timedelta(days=_days_for(payload.type)),
        published_at=None,
    )

    item: Item | None = None
    for _ in range(5):
        item = Item(item_no=_next_item_no(db, payload.type), **values)
        db.add(item)
        try:
            db.commit()
            break
        except IntegrityError:
            # 并发下 item_no 唯一键冲突，重新取号（架构 8.5）
            db.rollback()
            item = None
    if item is None:
        raise BizError(ErrorCode.STATE_CONFLICT, "信息编号生成冲突，请重试")

    _replace_images(db, item.id, images)
    _write_log(db, item.id, None, target, user.id)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "item_no": item.item_no, "status": item.status.value, "duplicate_hint": _duplicate_hint(db, item)}


def update(db: Session, user: User, item_id: int, payload: ItemUpsertRequest) -> dict[str, Any]:
    """API-ITEM-03：编辑后回到待审核（待审核态编辑视为撤回）。"""
    item = _owned(db, user, item_id)
    if item.status not in EDITABLE_STATUSES:
        raise BizError(ErrorCode.STATE_CONFLICT, "当前状态不可编辑")
    if payload.type != item.type:
        raise BizError(ErrorCode.BAD_REQUEST, "信息类型不可更改")

    values = _content_values(db, payload)
    images = _images(payload.images)
    if item.status in REVIEW_AFTER_EDIT or payload.submit:
        target = ItemStatus.PENDING
    elif item.status == ItemStatus.PENDING:
        target = ItemStatus.DRAFT
    elif item.status == ItemStatus.REJECTED:
        target = ItemStatus.REJECTED
    else:
        target = ItemStatus.DRAFT

    changed = _conditional_update(db, item, values, target)
    _replace_images(db, item.id, images)
    if changed:
        _write_log(db, item.id, item.status, target, user.id, remark="编辑后重新提交" if target == ItemStatus.PENDING else None)
    db.commit()
    db.refresh(item)
    return {
        "id": item.id,
        "item_no": item.item_no,
        "status": item.status.value,
        "duplicate_hint": _duplicate_hint(db, item) if target == ItemStatus.PENDING else None,
        "detail": detail(db, user, item.id),
    }


def mine(
    db: Session,
    user: User,
    statuses: list[ItemStatus] | None,
    item_type: ItemType | None,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """API-ITEM-04：我的发布，默认按最近创建倒序。"""
    conditions = [Item.publisher_id == user.id, Item.deleted_at.is_(None)]
    if statuses:
        conditions.append(Item.status.in_(statuses))
    if item_type is not None:
        conditions.append(Item.type == item_type)
    total = db.scalar(select(func.count(Item.id)).where(*conditions)) or 0
    rows = db.scalars(
        select(Item)
        .where(*conditions)
        .order_by(Item.created_at.desc(), Item.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return {"items": summaries(db, list(rows)), "total": total, "page": page, "page_size": page_size}


def _owned(db: Session, user: User, item_id: int) -> Item:
    item = db.get(Item, item_id)
    if item is None or item.deleted_at is not None:
        raise BizError(ErrorCode.NOT_FOUND, "信息不存在或已删除")
    if item.publisher_id != user.id and not _is_admin(user):
        raise BizError(ErrorCode.FORBIDDEN, "只能操作自己发布的信息")
    return item


def _reason(raw: str | None, required: bool = True) -> str | None:
    value = (raw or "").strip()
    if required and not value:
        raise BizError(ErrorCode.BAD_REQUEST, "请填写操作原因")
    if len(value) > 100:
        raise BizError(ErrorCode.BAD_REQUEST, "操作原因不能超过 100 字")
    return value or None


def change_status(
    db: Session,
    item: Item,
    target: ItemStatus,
    operator_id: int | None,
    *,
    remark: str | None = None,
    source: str = "user",
    extra: dict[str, Any] | None = None,
) -> None:
    """供认领等其它模块推进信息状态：乐观锁失败抛 40901，不提交事务。"""
    changed = _conditional_update(db, item, extra or {}, target)
    if changed:
        _write_log(db, item.id, item.status, target, operator_id, source=source, remark=remark)


def _transition(
    db: Session,
    user: User,
    item: Item,
    target: ItemStatus,
    remark: str | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    change_status(db, item, target, user.id, remark=remark, extra=extra)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "item_no": item.item_no, "status": item.status.value}


def offline(db: Session, user: User, item_id: int, reason: str | None) -> dict[str, Any]:
    """API-ITEM-05 下架：仅在售二手可下架（PRD 8.2）。"""
    item = _owned(db, user, item_id)
    if item.type != ItemType.SALE or item.status != ItemStatus.ON_SALE:
        raise BizError(ErrorCode.STATE_CONFLICT, "仅在售商品可以下架")
    value = _reason(reason)
    return _transition(db, user, item, ItemStatus.OFF_SHELF, remark=value, extra={"close_reason": value})


def close(db: Session, user: User, item_id: int, reason: str | None) -> dict[str, Any]:
    """API-ITEM-05 关闭：公示中的失物招领（PRD 8.1）。"""
    item = _owned(db, user, item_id)
    if item.type == ItemType.SALE or item.status != ItemStatus.PUBLISHED:
        raise BizError(ErrorCode.STATE_CONFLICT, "仅公示中的失物招领可以关闭")
    value = _reason(reason)
    return _transition(db, user, item, ItemStatus.CLOSED, remark=value, extra={"close_reason": value})


def withdraw(db: Session, user: User, item_id: int) -> dict[str, Any]:
    """待审核撤回为草稿（PRD 8.1 / 8.2）。"""
    item = _owned(db, user, item_id)
    if item.status != ItemStatus.PENDING:
        raise BizError(ErrorCode.STATE_CONFLICT, "仅待审核信息可以撤回")
    return _transition(db, user, item, ItemStatus.DRAFT, remark="发布者撤回")


def repost(db: Session, user: User, item_id: int) -> dict[str, Any]:
    """API-ITEM-05 重新发布：已过期 / 已关闭 / 已下架复制为新信息并直接提交审核。"""
    item = _owned(db, user, item_id)
    if item.status not in (ItemStatus.EXPIRED, ItemStatus.CLOSED, ItemStatus.OFF_SHELF):
        raise BizError(ErrorCode.STATE_CONFLICT, "仅已过期、已关闭或已下架的信息可重新发布")
    _check_publish_limit(db, user)
    images = [
        ItemImageInput(url=image.url, width=image.width, height=image.height)
        for image in _images_of(db, [item.id]).get(item.id, [])
    ]
    copy = Item(
        item_no=_next_item_no(db, item.type),
        type=item.type,
        title=item.title,
        category_id=item.category_id,
        campus_id=item.campus_id,
        location_text=item.location_text,
        happened_at=utcnow(),
        price=item.price,
        original_price=item.original_price,
        item_condition=item.item_condition,
        negotiable=item.negotiable,
        description=item.description,
        verify_question=item.verify_question,
        verify_answer_hash=item.verify_answer_hash,
        status=ItemStatus.PENDING,
        publisher_id=user.id,
        view_count=0,
        expire_at=utcnow() + timedelta(days=_days_for(item.type)),
        published_at=None,
    )
    db.add(copy)
    db.commit()
    _replace_images(db, copy.id, images)
    _write_log(db, copy.id, None, ItemStatus.PENDING, user.id, remark=f"由 {item.item_no} 重新发布")
    db.commit()
    db.refresh(copy)
    return {"id": copy.id, "item_no": copy.item_no, "status": copy.status.value}


def remove(db: Session, user: User, item_id: int) -> dict[str, Any]:
    """草稿 / 驳回 / 过期等状态软删除（AGENTS.md 禁止物理删除业务历史）。"""
    item = _owned(db, user, item_id)
    if item.status not in DELETABLE_STATUSES:
        raise BizError(ErrorCode.STATE_CONFLICT, "当前状态不可删除")
    result = db.execute(
        sa_update(Item)
        .where(Item.id == item.id, Item.status == item.status, Item.version == item.version)
        .values(deleted_at=utcnow(), version=Item.version + 1, updated_at=utcnow())
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 0:
        db.rollback()
        raise BizError(ErrorCode.STATE_CONFLICT)
    db.commit()
    return {"id": item.id, "deleted": True}
