"""举报服务（API-REPORT-01）与管理端工单处置（API-ADMIN-04）。

规则（PRD FR-07-01 / FR-07-03，BR-11 / BR-16）：
- 说明 ≥10 字、证据 ≤3 张、不能举报自己的内容
- 同一用户对同一对象 24 小时内限 1 次（重复返回 40902 并带工单状态）
- 处置动作必须填写结论说明；下架仅置为违规下架，保留原始数据
- 处置后通知举报人与被处置方，并写审计日志
"""

from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy import update as sa_update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BizError
from app.core.response import ErrorCode
from app.core.timeutil import to_iso_z, utcnow
from app.models.audit import AuditLog
from app.models.item import Item, ItemStatus
from app.models.report import (
    Report,
    ReportAction,
    ReportReasonType,
    ReportStatus,
    ReportTargetType,
)
from app.models.user import User, UserRole, UserStatus
from app.models.violation import UserViolation
from app.services import item as item_service
from app.services import dict as dict_service
from app.services import notification as notification_service

DAILY_LIMIT = 20
DUPLICATE_HOURS = 24
MAX_EVIDENCE = 3
REASON_LABEL: dict[ReportReasonType, str] = {
    ReportReasonType.FAKE: "虚假信息",
    ReportReasonType.BANNED_GOODS: "违禁物品",
    ReportReasonType.FRAUD: "诈骗",
    ReportReasonType.HARASS: "骚扰",
    ReportReasonType.INFRINGE: "侵权",
    ReportReasonType.OTHER: "其他",
}
ACTION_LABEL: dict[ReportAction, str] = {
    ReportAction.DISMISS: "驳回举报",
    ReportAction.REMOVE: "下架内容",
    ReportAction.WARN: "警告",
    ReportAction.LIMIT: "限制发布或交易",
    ReportAction.BAN: "封禁",
}
# 已下架 / 已失效内容不再接受新举报（PG-11 异常与空态）
REPORTABLE_ITEM_STATUS: set[ItemStatus] = {
    ItemStatus.PUBLISHED,
    ItemStatus.CLAIMING,
    ItemStatus.TO_HANDOVER,
    ItemStatus.RETURNED,
    ItemStatus.ON_SALE,
    ItemStatus.RESERVED,
    ItemStatus.SOLD,
    ItemStatus.REMOVED,
}


def _report_or_404(db: Session, report_id: int) -> Report:
    report = db.get(Report, report_id)
    if report is None:
        raise BizError(ErrorCode.NOT_FOUND, "举报工单不存在")
    return report


def _is_admin(user: User) -> bool:
    return user.role in (UserRole.AUDITOR, UserRole.ADMIN)


def _next_report_no(db: Session) -> str:
    prefix = f"RP{utcnow():%Y%m%d}"
    last = db.scalar(select(func.max(Report.report_no)).where(Report.report_no.like(f"{prefix}%")))
    sequence = int(last[len(prefix) :]) + 1 if last else 1
    return f"{prefix}{sequence:04d}"


def _validate_description(raw: str) -> str:
    value = raw.strip()
    if len(value) < 10:
        raise BizError(ErrorCode.VALIDATION, "举报说明至少 10 字")
    if len(value) > 500:
        raise BizError(ErrorCode.BAD_REQUEST, "举报说明不能超过 500 字")
    return value


def _validate_evidence(urls: list[str]) -> list[str]:
    if len(urls) > MAX_EVIDENCE:
        raise BizError(ErrorCode.BAD_REQUEST, f"证据图片最多 {MAX_EVIDENCE} 张")
    result: list[str] = []
    for raw in urls:
        url = raw.strip()
        if not url.startswith(("/uploads/", "http://", "https://")):
            raise BizError(ErrorCode.BAD_REQUEST, "证据图片地址不合法")
        result.append(url)
    return result


def _check_rate(db: Session, user: User) -> None:
    since = utcnow() - timedelta(days=1)
    used = db.scalar(
        select(func.count(Report.id)).where(Report.reporter_id == user.id, Report.created_at >= since)
    )
    if (used or 0) >= DAILY_LIMIT:
        raise BizError(ErrorCode.RATE_LIMITED, f"举报已达每日上限（{DAILY_LIMIT} 次），请明日再试")


def _target_of(db: Session, target_type: ReportTargetType, target_id: int) -> Item | User:
    if target_type == ReportTargetType.ITEM:
        item = db.get(Item, target_id)
        if item is None or item.deleted_at is not None:
            raise BizError(ErrorCode.NOT_FOUND, "被举报内容不存在或已删除")
        if item.status not in REPORTABLE_ITEM_STATUS:
            raise BizError(ErrorCode.VALIDATION, "该内容已下架，无需举报")
        return item
    target = db.get(User, target_id)
    if target is None:
        raise BizError(ErrorCode.NOT_FOUND, "被举报用户不存在")
    return target


def _report_card(report: Report, *, detail: bool = False) -> dict[str, Any]:
    card: dict[str, Any] = {
        "id": report.id,
        "report_no": report.report_no,
        "target_type": report.target_type.value,
        "target_id": report.target_id,
        "reason_type": report.reason_type.value,
        "reason_label": REASON_LABEL[report.reason_type],
        "status": report.status.value,
        "description": report.description,
        "evidence_images": report.evidence_images or [],
        "action_taken": report.action_taken,
        "note": report.note,
        "created_at": to_iso_z(report.created_at),
        "handled_at": to_iso_z(report.handled_at),
        "handled_by": report.handled_by,
    }
    if detail:
        card["reporter_id"] = report.reporter_id
    return card


def submit(db: Session, user: User, payload: Any) -> dict[str, Any]:
    """API-REPORT-01：提交举报；24 小时内重复举报返回 40902 并附原工单。"""
    target_type = ReportTargetType(payload.target_type)
    target = _target_of(db, target_type, payload.target_id)
    if target_type == ReportTargetType.ITEM and target.publisher_id == user.id:
        raise BizError(ErrorCode.BAD_REQUEST, "不能举报自己发布的内容")
    if target_type == ReportTargetType.USER and target.id == user.id:
        raise BizError(ErrorCode.BAD_REQUEST, "不能举报自己")

    _check_rate(db, user)
    description = _validate_description(payload.description)
    dict_service.enforce_text(db, description)
    evidence = _validate_evidence(payload.evidence or [])
    reason_type = ReportReasonType(payload.reason_type)

    since = utcnow() - timedelta(hours=DUPLICATE_HOURS)
    duplicate = db.scalars(
        select(Report)
        .where(
            Report.reporter_id == user.id,
            Report.target_type == target_type,
            Report.target_id == payload.target_id,
            Report.created_at >= since,
        )
        .order_by(Report.id.desc())
        .limit(1)
    ).first()
    if duplicate is not None:
        raise BizError(
            ErrorCode.DUPLICATE,
            "你已在 24 小时内举报过该对象，平台已受理",
            data={"report_no": duplicate.report_no, "status": duplicate.status.value},
        )

    report = Report(
        report_no=_next_report_no(db),
        target_type=target_type,
        target_id=payload.target_id,
        reporter_id=user.id,
        reason_type=reason_type,
        description=description,
        evidence_images=evidence or None,
        status=ReportStatus.PENDING,
    )
    for _ in range(5):
        try:
            db.add(report)
            db.commit()
            break
        except IntegrityError:
            db.rollback()
            report = Report(
                report_no=_next_report_no(db),
                target_type=target_type,
                target_id=payload.target_id,
                reporter_id=user.id,
                reason_type=reason_type,
                description=description,
                evidence_images=evidence or None,
                status=ReportStatus.PENDING,
            )
    else:
        raise BizError(ErrorCode.STATE_CONFLICT, "举报编号生成冲突，请重试")

    db.refresh(report)
    return {"report_no": report.report_no, "status": report.status.value, "created_at": to_iso_z(report.created_at)}


def mine_for_target(db: Session, user: User, target_type: ReportTargetType, target_id: int) -> dict[str, Any] | None:
    """详情页展示「你已举报」状态（PG-11）。"""
    row = db.scalars(
        select(Report)
        .where(
            Report.reporter_id == user.id,
            Report.target_type == target_type,
            Report.target_id == target_id,
        )
        .order_by(Report.id.desc())
        .limit(1)
    ).first()
    if row is None:
        return None
    return {"id": row.id, "report_no": row.report_no, "status": row.status.value, "created_at": to_iso_z(row.created_at)}


def _target_title(db: Session, report: Report) -> str:
    if report.target_type == ReportTargetType.ITEM:
        item = db.get(Item, report.target_id)
        return item.title if item else "内容已删除"
    target = db.get(User, report.target_id)
    return target.nickname if target else "用户已注销"


def list_for_admin(
    db: Session,
    status: str | None,
    target_type: str | None,
    page: int,
    page_size: int,
) -> dict[str, Any]:
    """API-ADMIN-04：工单列表，按状态与对象类型筛选，附同一对象历史举报数。"""
    conditions: list[Any] = []
    if status:
        try:
            conditions.append(Report.status == ReportStatus(status.strip().upper()))
        except ValueError as exc:
            raise BizError(ErrorCode.BAD_REQUEST, "未知的工单状态") from exc
    if target_type:
        try:
            conditions.append(Report.target_type == ReportTargetType(target_type.strip().upper()))
        except ValueError as exc:
            raise BizError(ErrorCode.BAD_REQUEST, "未知的对象类型") from exc

    total = db.scalar(select(func.count(Report.id)).where(*conditions)) or 0
    rows = db.scalars(
        select(Report)
        .where(*conditions)
        .order_by(Report.created_at.desc(), Report.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    counts: dict[tuple[str, int], int] = {}
    if rows:
        keys = {(row.target_type.value, row.target_id) for row in rows}
        for target_type_value, target_id in keys:
            count = db.scalar(
                select(func.count(Report.id)).where(
                    Report.target_type == ReportTargetType(target_type_value),
                    Report.target_id == target_id,
                )
            )
            counts[(target_type_value, target_id)] = int(count or 0)

    items: list[dict[str, Any]] = []
    for row in rows:
        card = _report_card(row, detail=True)
        card["target_title"] = _target_title(db, row)
        card["target_report_count"] = counts.get((row.target_type.value, row.target_id), 1)
        reporter = db.get(User, row.reporter_id)
        card["reporter"] = (
            {"id": reporter.id, "nickname": reporter.nickname, "college": reporter.college} if reporter else None
        )
        items.append(card)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def _update(db: Session, report: Report, values: dict[str, Any]) -> None:
    payload = dict(values)
    payload["version"] = Report.version + 1
    payload["updated_at"] = utcnow()
    result = db.execute(
        sa_update(Report)
        .where(Report.id == report.id, Report.status == report.status, Report.version == report.version)
        .values(**payload)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 0:
        db.rollback()
        raise BizError(ErrorCode.STATE_CONFLICT, "该工单已被其他审核员处理")


def accept(db: Session, operator: User, report_id: int) -> dict[str, Any]:
    """API-ADMIN-04 受理：PENDING → PROCESSING，记录受理人与时间。"""
    report = _report_or_404(db, report_id)
    if report.status != ReportStatus.PENDING:
        raise BizError(ErrorCode.STATE_CONFLICT, "只有待受理的工单可以受理")
    _update(
        db,
        report,
        {"status": ReportStatus.PROCESSING.value, "handled_by": operator.id, "handled_at": utcnow()},
    )
    db.commit()
    db.refresh(report)
    return {
        "id": report.id,
        "status": report.status.value,
        "handled_by": report.handled_by,
        "handled_at": to_iso_z(report.handled_at),
    }


def _apply_action(
    db: Session, operator: User, report: Report, action: ReportAction, days: int
) -> tuple[dict[str, Any], dict[str, Any]]:
    """执行处置动作，返回写入审计日志需要的 before / after。"""
    before: dict[str, Any] = {"report_status": report.status.value}
    after: dict[str, Any] = {
        "report_status": ReportStatus.REJECTED.value
        if action == ReportAction.DISMISS
        else ReportStatus.RESOLVED.value,
        "action": action.value,
    }
    target_user_id: int | None = None
    if report.target_type == ReportTargetType.ITEM:
        item = db.get(Item, report.target_id)
        if item is not None:
            target_user_id = item.publisher_id
            before["item_status"] = item.status.value
            if action == ReportAction.REMOVE and item.status not in (ItemStatus.SOLD, ItemStatus.RETURNED):
                item_service.change_status(
                    db, item, ItemStatus.REMOVED, operator.id, remark=report.note or "举报处置下架", source="admin"
                )
                after["item_status"] = ItemStatus.REMOVED.value
    else:
        target_user_id = report.target_id

    if target_user_id is not None and action in (ReportAction.REMOVE, ReportAction.WARN, ReportAction.LIMIT, ReportAction.BAN):
        target_user = db.get(User, target_user_id)
        if target_user is not None:
            before["user_status"] = target_user.status.value
            end_at = None
            if action in (ReportAction.LIMIT, ReportAction.BAN):
                end_at = utcnow() + timedelta(days=days)
                target_user.status = UserStatus.LIMITED if action == ReportAction.LIMIT else UserStatus.BANNED
                if action == ReportAction.LIMIT:
                    target_user.limited_until = end_at
                else:
                    target_user.banned_until = end_at
            target_user.violation_count += 1
            db.add(
                UserViolation(
                    user_id=target_user.id,
                    type="REPORT",
                    action=action.value,
                    reason=report.note,
                    report_id=report.id,
                    operator_id=operator.id,
                    start_at=utcnow(),
                    end_at=end_at,
                )
            )
            after["user_status"] = target_user.status.value
            notification_service.push(
                db,
                target_user.id,
                "report_handled",
                f"你的内容被举报并处理：{ACTION_LABEL[action]}",
                report.note,
                ref_type="report",
                ref_id=report.id,
            )
    return before, after


def handle(db: Session, operator: User, report_id: int, payload: Any) -> dict[str, Any]:
    """API-ADMIN-04 处置：动作与结论必填，处置后通知双方并写审计日志。"""
    report = _report_or_404(db, report_id)
    if report.status in (ReportStatus.RESOLVED, ReportStatus.REJECTED, ReportStatus.REVOKED):
        raise BizError(ErrorCode.STATE_CONFLICT, "该工单已处置，请勿重复提交")
    action = ReportAction(payload.action_taken)
    note = (payload.note or "").strip()
    if not note:
        raise BizError(ErrorCode.VALIDATION, "请填写处置结论说明")
    if len(note) > 200:
        raise BizError(ErrorCode.BAD_REQUEST, "处置说明不能超过 200 字")
    days = payload.days or 7
    if action in (ReportAction.LIMIT, ReportAction.BAN) and not 1 <= days <= 365:
        raise BizError(ErrorCode.BAD_REQUEST, "处置期限需为 1—365 天")

    report.note = note
    report.action_taken = action.value
    before, after = _apply_action(db, operator, report, action, days)
    _update(
        db,
        report,
        {
            "status": ReportStatus.REJECTED.value if action == ReportAction.DISMISS else ReportStatus.RESOLVED.value,
            "handled_by": operator.id,
            "handled_at": utcnow(),
        },
    )
    notification_service.push(
        db,
        report.reporter_id,
        "report_result",
        f"你举报的内容已处理：{ACTION_LABEL[action]}",
        note,
        ref_type="report",
        ref_id=report.id,
    )
    db.add(
        AuditLog(
            operator_id=operator.id,
            action="report.handle",
            target_type="report",
            target_id=report.id,
            before=before,
            after=after,
        )
    )
    db.commit()
    db.refresh(report)
    return {
        "id": report.id,
        "status": report.status.value,
        "action_taken": report.action_taken,
        "note": report.note,
        "handled_at": to_iso_z(report.handled_at),
    }
