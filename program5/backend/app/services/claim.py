"""认领服务（API-CLAIM-01~04）：申请、审批、交接双确认、撤回。

状态约定（PRD 8.1 / BR-03 / BR-04 / BR-05）：
- 提交申请：item PUBLISHED → CLAIMING，同一物品只能有一条 WAIT（唯一索引兜底）
- 通过：claim WAIT → APPROVED，item CLAIMING → TO_HANDOVER
- 驳回 / 撤回：claim → REJECTED / CANCELED，item CLAIMING → PUBLISHED
- 双方确认交接：claim settle_mode=BOTH，item TO_HANDOVER → RETURNED
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy import update as sa_update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.crypto import decrypt_phone, mask_phone_tail
from app.core.errors import BizError
from app.core.response import ErrorCode
from app.core.security import hash_answer, verify_answer
from app.core.timeutil import to_iso_z, utcnow
from app.models.claim import ClaimApplication, ClaimStatus, SettleMode
from app.models.item import Item, ItemImage, ItemStatus, ItemType
from app.models.reference import Campus, Category
from app.models.user import User, UserRole
from app.schemas.claim import ClaimCreateRequest, ClaimHandoverRequest
from app.services import item as item_service
from app.services import notification as notification_service

APPLY_DAILY_LIMIT = 2
WITHDRAW_COOLDOWN_HOURS = 24
HANDOVER_EXPIRE_HOURS = 48


def _is_admin(user: User) -> bool:
    return user.role in (UserRole.AUDITOR, UserRole.ADMIN)


def _claim_or_404(db: Session, claim_id: int) -> ClaimApplication:
    claim = db.get(ClaimApplication, claim_id)
    if claim is None:
        raise BizError(ErrorCode.NOT_FOUND, "认领申请不存在")
    return claim


def _item_of(db: Session, claim: ClaimApplication) -> Item:
    item = db.get(Item, claim.item_id)
    if item is None or item.deleted_at is not None:
        raise BizError(ErrorCode.NOT_FOUND, "关联信息不存在或已删除")
    return item


def _claim_update(db: Session, claim: ClaimApplication, values: dict[str, Any]) -> None:
    """乐观锁：UPDATE ... WHERE id=? AND status=? AND version=?（ADR-006）。"""
    payload = dict(values)
    payload["version"] = ClaimApplication.version + 1
    payload["updated_at"] = utcnow()
    result = db.execute(
        sa_update(ClaimApplication)
        .where(
            ClaimApplication.id == claim.id,
            ClaimApplication.status == claim.status,
            ClaimApplication.version == claim.version,
        )
        .values(**payload)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 0:
        db.rollback()
        raise BizError(ErrorCode.STATE_CONFLICT, "申请状态已变化，请刷新后重试")


def _person(user: User | None, reveal: bool) -> dict[str, Any] | None:
    if user is None:
        return None
    return {
        "id": user.id,
        "nickname": user.nickname,
        "college": user.college,
        "grade": user.grade,
        "violation_count": user.violation_count,
        "phone": decrypt_phone(user.phone) if reveal else None,
        "phone_masked": mask_phone_tail(user.phone_tail),
    }


def _handover_block(claim: ClaimApplication) -> dict[str, Any]:
    return {
        "place": claim.handover_place,
        "at": to_iso_z(claim.handover_at),
        "deliver_confirmed_at": to_iso_z(claim.deliver_confirmed_at),
        "receive_confirmed_at": to_iso_z(claim.receive_confirmed_at),
        "settle_mode": claim.settle_mode.value if claim.settle_mode else None,
        "expire_hours": HANDOVER_EXPIRE_HOURS,
    }


def _claim_card(claim: ClaimApplication, item: Item, applicant: User | None) -> dict[str, Any]:
    approved = claim.status == ClaimStatus.APPROVED
    caps: list[str] = []
    if claim.status == ClaimStatus.WAIT:
        caps += ["approve", "reject"]
    if approved and claim.deliver_confirmed_at is None:
        caps.append("deliver")
    return {
        "id": claim.id,
        "status": claim.status.value,
        "description": claim.description,
        "features": claim.features,
        "evidence_images": claim.evidence_images or [],
        "answer_correct": claim.answer_correct,
        "created_at": to_iso_z(claim.created_at),
        "reviewed_at": to_iso_z(claim.reviewed_at),
        "reject_reason": claim.reject_reason,
        "item": {
            "id": item.id,
            "item_no": item.item_no,
            "title": item.title,
            "type": item.type.value,
            "status": item.status.value,
        },
        # 达成流转（APPROVED）后才对发布者展示申请人手机号
        "applicant": _person(applicant, reveal=approved),
        "handover": _handover_block(claim),
        "capabilities": caps,
    }


def _parse_statuses(raw: str | None) -> list[ClaimStatus]:
    values: list[ClaimStatus] = []
    for part in (raw or "").split(","):
        token = part.strip().upper()
        if not token:
            continue
        try:
            values.append(ClaimStatus(token))
        except ValueError as exc:
            raise BizError(ErrorCode.BAD_REQUEST, f"未知的申请状态：{token}") from exc
    return values


def _validate_evidence(urls: list[str]) -> list[str]:
    result: list[str] = []
    for raw in urls:
        url = raw.strip()
        if not url.startswith(("/uploads/", "http://", "https://")):
            raise BizError(ErrorCode.BAD_REQUEST, "凭证图片地址不合法")
        result.append(url)
    return result


def _check_limits(db: Session, user: User, item_id: int) -> None:
    since = utcnow() - timedelta(hours=24)
    attempts = db.scalar(
        select(func.count(ClaimApplication.id)).where(
            ClaimApplication.item_id == item_id,
            ClaimApplication.applicant_id == user.id,
            ClaimApplication.created_at >= since,
        )
    )
    if (attempts or 0) >= APPLY_DAILY_LIMIT:
        raise BizError(ErrorCode.BAD_REQUEST, f"24 小时内对同一物品最多申请 {APPLY_DAILY_LIMIT} 次")
    canceled = db.scalar(
        select(ClaimApplication.updated_at)
        .where(
            ClaimApplication.item_id == item_id,
            ClaimApplication.applicant_id == user.id,
            ClaimApplication.status == ClaimStatus.CANCELED,
            ClaimApplication.updated_at >= utcnow() - timedelta(hours=WITHDRAW_COOLDOWN_HOURS),
        )
        .order_by(ClaimApplication.updated_at.desc())
        .limit(1)
    )
    if canceled is not None:
        raise BizError(ErrorCode.BAD_REQUEST, "撤回后 24 小时内不可重复申请该物品")


def apply(db: Session, user: User, item_id: int, payload: ClaimCreateRequest) -> dict[str, Any]:
    """API-CLAIM-01：提交认领申请（同一物品仅一条待审批，插入冲突转 40902）。"""
    item = db.get(Item, item_id)
    if item is None or item.deleted_at is not None:
        raise BizError(ErrorCode.NOT_FOUND, "信息不存在或已删除")
    if item.type == ItemType.SALE:
        raise BizError(ErrorCode.BAD_REQUEST, "二手商品不支持认领")
    if item.publisher_id == user.id:
        raise BizError(ErrorCode.BAD_REQUEST, "不能认领自己发布的信息")
    if item.status == ItemStatus.CLAIMING:
        raise BizError(ErrorCode.DUPLICATE, "该物品已有待审批的认领申请，请排队等待")
    if item.status != ItemStatus.PUBLISHED:
        raise BizError(ErrorCode.STATE_CONFLICT, "当前状态不支持认领")

    _check_limits(db, user, item.id)

    answer = (payload.answer or "").strip()
    answer_correct: bool | None = None
    if item.verify_question:
        if not answer:
            raise BizError(ErrorCode.BAD_REQUEST, "请回答发布者设置的验证问题")
        if item.verify_answer_hash:
            answer_correct = verify_answer(answer, item.verify_answer_hash)
            if not answer_correct:
                raise BizError(ErrorCode.BAD_REQUEST, "验证问题回答不正确")

    claim = ClaimApplication(
        item_id=item.id,
        applicant_id=user.id,
        description=payload.description.strip(),
        features=payload.features.strip(),
        evidence_images=_validate_evidence(payload.evidence_images) or None,
        answer_hash=hash_answer(answer) if answer else None,
        answer_correct=answer_correct,
        status=ClaimStatus.WAIT,
    )
    db.add(claim)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise BizError(ErrorCode.DUPLICATE, "该物品已有待审批的认领申请，请排队等待") from exc

    item_service.change_status(db, item, ItemStatus.CLAIMING, user.id, remark="收到认领申请")
    notification_service.push(
        db,
        item.publisher_id,
        "claim_received",
        "收到新的认领申请",
        f"《{item.title}》有新的认领申请，请及时审批",
        ref_type="claim",
        ref_id=claim.id,
    )
    db.commit()
    db.refresh(claim)
    db.refresh(item)
    return {
        "claim_id": claim.id,
        "status": claim.status.value,
        "item_status": item.status.value,
        "answer_correct": claim.answer_correct,
    }


def list_for_item(
    db: Session,
    user: User,
    item_id: int,
    statuses: str | None,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """API-CLAIM-02：发布者查看申请列表（管理员可代查）。"""
    item = db.get(Item, item_id)
    if item is None or item.deleted_at is not None:
        raise BizError(ErrorCode.NOT_FOUND, "信息不存在或已删除")
    if item.publisher_id != user.id and not _is_admin(user):
        raise BizError(ErrorCode.FORBIDDEN, "只能查看自己发布信息的认领申请")

    conditions = [ClaimApplication.item_id == item.id]
    values = _parse_statuses(statuses)
    if values:
        conditions.append(ClaimApplication.status.in_(values))
    total = db.scalar(select(func.count(ClaimApplication.id)).where(*conditions)) or 0
    rows = db.scalars(
        select(ClaimApplication)
        .where(*conditions)
        .order_by(ClaimApplication.created_at.desc(), ClaimApplication.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    applicants = {}
    ids = {claim.applicant_id for claim in rows}
    if ids:
        applicants = {row.id: row for row in db.scalars(select(User).where(User.id.in_(ids))).all()}
    return {
        "items": [_claim_card(claim, item, applicants.get(claim.applicant_id)) for claim in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def _review_common(db: Session, user: User, claim_id: int) -> tuple[ClaimApplication, Item]:
    claim = _claim_or_404(db, claim_id)
    item = _item_of(db, claim)
    if item.publisher_id != user.id:
        raise BizError(ErrorCode.FORBIDDEN, "只能审批自己发布信息的认领申请")
    if claim.status != ClaimStatus.WAIT:
        raise BizError(ErrorCode.STATE_CONFLICT, "该申请已处理，请刷新后查看")
    if item.status != ItemStatus.CLAIMING:
        raise BizError(ErrorCode.STATE_CONFLICT, "信息当前状态不允许审批")
    return claim, item


def approve(db: Session, user: User, claim_id: int) -> dict[str, Any]:
    """API-CLAIM-03 通过：其余待审批自动驳回（BR-04），信息转待交接。"""
    claim, item = _review_common(db, user, claim_id)
    now = utcnow()
    _claim_update(
        db,
        claim,
        {"status": ClaimStatus.APPROVED.value, "reviewed_by": user.id, "reviewed_at": now},
    )
    rejected = db.scalars(
        select(ClaimApplication.id).where(
            ClaimApplication.item_id == item.id,
            ClaimApplication.status == ClaimStatus.WAIT,
            ClaimApplication.id != claim.id,
        )
    ).all()
    if rejected:
        db.execute(
            sa_update(ClaimApplication)
            .where(ClaimApplication.id.in_(rejected), ClaimApplication.status == ClaimStatus.WAIT)
            .values(status=ClaimStatus.REJECTED, reject_reason="同物品已有申请通过", reviewed_at=now)
            .execution_options(synchronize_session=False)
        )
    item_service.change_status(db, item, ItemStatus.TO_HANDOVER, user.id, remark="认领申请通过")
    notification_service.push(
        db,
        claim.applicant_id,
        "claim_approved",
        "认领申请已通过",
        f"《{item.title}》的认领申请已通过，请与发布者约定交接",
        ref_type="claim",
        ref_id=claim.id,
    )
    notification_service.push(
        db,
        item.publisher_id,
        "claim_approved_owner",
        "你已通过认领申请",
        f"《{item.title}》的认领申请已通过，请按约定完成交接",
        ref_type="claim",
        ref_id=claim.id,
    )
    db.commit()
    db.refresh(claim)
    db.refresh(item)
    applicant = db.get(User, claim.applicant_id)
    return {
        "claim_id": claim.id,
        "status": claim.status.value,
        "item_status": item.status.value,
        "handover": {
            "counterpart_phone": _person(applicant, reveal=True)["phone"] if applicant else None,
            "counterpart_phone_masked": mask_phone_tail(applicant.phone_tail) if applicant else None,
            "expire_hours": HANDOVER_EXPIRE_HOURS,
        },
        "rejected_claims": list(rejected),
    }


def reject(db: Session, user: User, claim_id: int, reason: str) -> dict[str, Any]:
    """API-CLAIM-03 驳回：理由必填（FR-04-02），信息回到公示中。"""
    claim, item = _review_common(db, user, claim_id)
    value = reason.strip()
    if not value:
        raise BizError(ErrorCode.BAD_REQUEST, "请填写驳回理由")
    _claim_update(
        db,
        claim,
        {
            "status": ClaimStatus.REJECTED.value,
            "reject_reason": value,
            "reviewed_by": user.id,
            "reviewed_at": utcnow(),
        },
    )
    item_service.change_status(db, item, ItemStatus.PUBLISHED, user.id, remark=f"认领驳回：{value}")
    notification_service.push(
        db,
        claim.applicant_id,
        "claim_rejected",
        "认领申请未通过",
        f"《{item.title}》的认领申请被驳回：{value}",
        ref_type="claim",
        ref_id=claim.id,
    )
    db.commit()
    db.refresh(claim)
    db.refresh(item)
    return {"claim_id": claim.id, "status": claim.status.value, "item_status": item.status.value}


def withdraw(db: Session, user: User, claim_id: int) -> dict[str, Any]:
    """API-CLAIM-04 撤回：申请人审批前撤回，24 小时内不可再次申请。"""
    claim = _claim_or_404(db, claim_id)
    if claim.applicant_id != user.id:
        raise BizError(ErrorCode.FORBIDDEN, "只能撤回自己的认领申请")
    if claim.status != ClaimStatus.WAIT:
        raise BizError(ErrorCode.STATE_CONFLICT, "只有待审批的申请可以撤回")
    item = _item_of(db, claim)
    _claim_update(db, claim, {"status": ClaimStatus.CANCELED.value})
    if item.status == ItemStatus.CLAIMING:
        item_service.change_status(db, item, ItemStatus.PUBLISHED, user.id, remark="申请人撤回认领")
    notification_service.push(
        db,
        item.publisher_id,
        "claim_withdrawn",
        "认领申请已撤回",
        f"《{item.title}》的申请人已撤回认领，信息回到公示中",
        ref_type="claim",
        ref_id=claim.id,
    )
    db.commit()
    db.refresh(claim)
    db.refresh(item)
    return {"claim_id": claim.id, "status": claim.status.value, "item_status": item.status.value}


def _naive_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value


def handover(db: Session, user: User, claim_id: int, payload: ClaimHandoverRequest) -> dict[str, Any]:
    """API-CLAIM-04 交接确认：发布者点「已交付」，申请人点「已收到」，双方完成即已归还。"""
    claim = _claim_or_404(db, claim_id)
    item = _item_of(db, claim)
    is_owner = item.publisher_id == user.id
    is_applicant = claim.applicant_id == user.id
    if payload.action == "DELIVER" and not is_owner:
        raise BizError(ErrorCode.FORBIDDEN, "只有发布者可以确认交付")
    if payload.action == "RECEIVE" and not is_applicant:
        raise BizError(ErrorCode.FORBIDDEN, "只有申请人可以确认收到")
    if claim.status != ClaimStatus.APPROVED:
        raise BizError(ErrorCode.STATE_CONFLICT, "当前申请状态不支持交接确认")
    if item.status != ItemStatus.TO_HANDOVER:
        raise BizError(ErrorCode.STATE_CONFLICT, "信息当前状态不支持交接确认")

    place = (payload.place or claim.handover_place or "").strip()
    at = _naive_utc(payload.time) or claim.handover_at
    if not 1 <= len(place) <= 100:
        raise BizError(ErrorCode.BAD_REQUEST, "请填写交接地点（1—100 字）")
    if at is None:
        raise BizError(ErrorCode.BAD_REQUEST, "请填写交接时间")

    now = utcnow()
    values: dict[str, Any] = {"handover_place": place, "handover_at": at}
    if payload.action == "DELIVER":
        if claim.deliver_confirmed_at is not None:
            raise BizError(ErrorCode.STATE_CONFLICT, "已确认交付，请勿重复提交")
        values["deliver_confirmed_at"] = now
    else:
        if claim.receive_confirmed_at is not None:
            raise BizError(ErrorCode.STATE_CONFLICT, "已确认收到，请勿重复提交")
        values["receive_confirmed_at"] = now

    delivered = claim.deliver_confirmed_at is not None or payload.action == "DELIVER"
    received = claim.receive_confirmed_at is not None or payload.action == "RECEIVE"
    if delivered and received:
        values["settle_mode"] = SettleMode.BOTH.value
        _claim_update(db, claim, values)
        item_service.change_status(db, item, ItemStatus.RETURNED, user.id, remark="双方确认交接完成")
        notification_service.push(
            db,
            claim.applicant_id,
            "handover_done",
            "交接已完成",
            f"《{item.title}》已完成交接，感谢使用校园平台",
            ref_type="item",
            ref_id=item.id,
        )
        notification_service.push(
            db,
            item.publisher_id,
            "handover_done_owner",
            "交接已完成",
            f"《{item.title}》已完成交接，信息转为已归还",
            ref_type="item",
            ref_id=item.id,
        )
    else:
        _claim_update(db, claim, values)
    db.commit()
    db.refresh(claim)
    db.refresh(item)
    return {
        "claim_id": claim.id,
        "status": claim.status.value,
        "item_status": item.status.value,
        "settle_mode": claim.settle_mode.value if claim.settle_mode else None,
        "handover": _handover_block(claim),
    }


def _cover_urls(db: Session, item_ids: list[int]) -> dict[int, str]:
    if not item_ids:
        return {}
    rows = db.execute(
        select(ItemImage.item_id, ItemImage.url)
        .where(ItemImage.item_id.in_(item_ids))
        .order_by(ItemImage.item_id, ItemImage.sort)
    ).all()
    covers: dict[int, str] = {}
    for item_id, url in rows:
        covers.setdefault(item_id, url)
    return covers


def mine(
    db: Session,
    user: User,
    statuses: str | None,
    item_id: int | None,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """PG-08 我的认领：申请人视角的申请进度、撤回与交接确认。"""
    conditions = [ClaimApplication.applicant_id == user.id]
    values = _parse_statuses(statuses)
    if values:
        conditions.append(ClaimApplication.status.in_(values))
    if item_id is not None:
        conditions.append(ClaimApplication.item_id == item_id)
    total = db.scalar(select(func.count(ClaimApplication.id)).where(*conditions)) or 0
    rows = db.scalars(
        select(ClaimApplication)
        .where(*conditions)
        .order_by(ClaimApplication.created_at.desc(), ClaimApplication.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    if not rows:
        return {"items": [], "total": total, "page": page, "page_size": page_size}

    items = {
        row.id: row for row in db.scalars(select(Item).where(Item.id.in_({c.item_id for c in rows}))).all()
    }
    covers = _cover_urls(db, list(items))
    category_ids = {item.category_id for item in items.values()}
    campus_ids = {item.campus_id for item in items.values()}
    categories = (
        {row.id: row.name for row in db.scalars(select(Category).where(Category.id.in_(category_ids))).all()}
        if category_ids
        else {}
    )
    campuses = (
        {row.id: row.name for row in db.scalars(select(Campus).where(Campus.id.in_(campus_ids))).all()}
        if campus_ids
        else {}
    )
    publishers = {
        row.id: row for row in db.scalars(select(User).where(User.id.in_({i.publisher_id for i in items.values()}))).all()
    }

    cards: list[dict[str, Any]] = []
    for claim in rows:
        item = items.get(claim.item_id)
        if item is None:
            continue
        approved = claim.status == ClaimStatus.APPROVED
        caps: list[str] = []
        if claim.status == ClaimStatus.WAIT:
            caps.append("withdraw")
        if approved and claim.receive_confirmed_at is None and item.status == ItemStatus.TO_HANDOVER:
            caps.append("receive")
        cards.append(
            {
                "id": claim.id,
                "status": claim.status.value,
                "description": claim.description,
                "features": claim.features,
                "created_at": to_iso_z(claim.created_at),
                "reject_reason": claim.reject_reason,
                "item": {
                    "id": item.id,
                    "item_no": item.item_no,
                    "title": item.title,
                    "type": item.type.value,
                    "status": item.status.value,
                    "location_text": item.location_text,
                    "cover_url": covers.get(item.id),
                    "category_name": categories.get(item.category_id),
                    "campus_name": campuses.get(item.campus_id),
                },
                "publisher": _person(publishers.get(item.publisher_id), reveal=approved),
                "handover": _handover_block(claim),
                "capabilities": caps,
            }
        )
    return {"items": cards, "total": total, "page": page, "page_size": page_size}
