"""字典服务：分类 / 校区 / 违规原因模板 / 敏感词（API-ADMIN-05，FR-08-02 / FR-08-04）。"""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BizError
from app.core.response import ErrorCode
from app.models.audit import AuditLog
from app.models.dict import DictEntry
from app.models.item import Item
from app.models.reference import Campus, Category
from app.models.user import User

DICT_TYPES = {"categories", "campuses", "reasons", "sensitive"}
DICT_TYPE_LABEL = {
    "categories": "分类",
    "campuses": "校区",
    "reasons": "违规原因模板",
    "sensitive": "敏感词",
}
ENTRY_TYPE = {"reasons": "REASON", "sensitive": "SENSITIVE"}
SENSITIVE_LEVELS = {"HIGH", "MEDIUM", "LOW"}


def _normalize(dict_type: str) -> str:
    value = dict_type.strip().lower()
    if value not in DICT_TYPES:
        raise BizError(ErrorCode.BAD_REQUEST, "字典类型仅支持 categories / campuses / reasons / sensitive")
    return value


def _ref_count(db: Session, dict_type: str, row_id: int) -> int:
    if dict_type == "categories":
        return int(db.scalar(select(func.count(Item.id)).where(Item.category_id == row_id)) or 0)
    if dict_type == "campuses":
        items = int(db.scalar(select(func.count(Item.id)).where(Item.campus_id == row_id)) or 0)
        users = int(db.scalar(select(func.count(User.id)).where(User.campus_id == row_id)) or 0)
        return items + users
    return 0


def _card(dict_type: str, row: Any) -> dict[str, Any]:
    if dict_type in ("categories", "campuses"):
        return {
            "id": row.id,
            "name": row.name,
            "parent_id": None,
            "sort_order": row.sort_order,
            "is_active": row.is_active,
            "level": None,
            "scope": getattr(row, "scope", None),
        }
    return {
        "id": row.id,
        "name": row.name,
        "parent_id": None,
        "sort_order": row.sort_order,
        "is_active": row.is_active,
        "level": row.level,
        "scope": None,
    }


def list_entries(db: Session, dict_type: str) -> dict[str, Any]:
    key = _normalize(dict_type)
    if key == "categories":
        rows = db.scalars(select(Category).order_by(Category.sort_order, Category.id)).all()
    elif key == "campuses":
        rows = db.scalars(select(Campus).order_by(Campus.sort_order, Campus.id)).all()
    else:
        rows = db.scalars(
            select(DictEntry)
            .where(DictEntry.dict_type == ENTRY_TYPE[key])
            .order_by(DictEntry.sort_order, DictEntry.id)
        ).all()
    items = []
    for row in rows:
        card = _card(key, row)
        card["ref_count"] = _ref_count(db, key, row.id)
        items.append(card)
    return {"type": key, "label": DICT_TYPE_LABEL[key], "items": items}


def _check_name(raw: str) -> str:
    name = (raw or "").strip()
    if not 1 <= len(name) <= 32:
        raise BizError(ErrorCode.BAD_REQUEST, "名称需为 1—32 字")
    return name


def create_entry(db: Session, operator: User, dict_type: str, payload: Any) -> dict[str, Any]:
    key = _normalize(dict_type)
    name = _check_name(payload.name)
    sort_order = int(payload.sort_order or 0)
    is_active = True if payload.is_active is None else bool(payload.is_active)

    try:
        if key == "categories":
            row = Category(name=name, scope=payload.scope or "both", sort_order=sort_order, is_active=is_active)
        elif key == "campuses":
            row = Campus(name=name, sort_order=sort_order, is_active=is_active)
        else:
            level = (payload.level or "MEDIUM").upper()
            if key == "sensitive" and level not in SENSITIVE_LEVELS:
                raise BizError(ErrorCode.BAD_REQUEST, "敏感词分级仅支持 HIGH / MEDIUM / LOW")
            row = DictEntry(
                dict_type=ENTRY_TYPE[key],
                name=name,
                level=level if key == "sensitive" else None,
                sort_order=sort_order,
                is_active=is_active,
            )
        db.add(row)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise BizError(ErrorCode.DUPLICATE, f"该{DICT_TYPE_LABEL[key]}已存在") from exc
    db.refresh(row)
    _audit(db, operator, f"dict.{key}.create", row.id, None, {"name": name})
    card = _card(key, row)
    card["ref_count"] = _ref_count(db, key, row.id)
    return card


def _audit(db: Session, operator: User, action: str, target_id: int, before: Any, after: Any) -> None:
    db.add(
        AuditLog(
            operator_id=operator.id,
            action=action,
            target_type="dict",
            target_id=target_id,
            before=before,
            after=after,
        )
    )
    db.commit()


def _get_row(db: Session, key: str, row_id: int) -> Any:
    if key == "categories":
        row = db.get(Category, row_id)
    elif key == "campuses":
        row = db.get(Campus, row_id)
    else:
        row = db.get(DictEntry, row_id)
        if row is not None and row.dict_type != ENTRY_TYPE[key]:
            row = None
    if row is None:
        raise BizError(ErrorCode.NOT_FOUND, "字典条目不存在")
    return row


def update_entry(db: Session, operator: User, dict_type: str, row_id: int, payload: Any) -> dict[str, Any]:
    key = _normalize(dict_type)
    row = _get_row(db, key, row_id)
    before = _card(key, row)
    if payload.name is not None:
        row.name = _check_name(payload.name)
    if payload.sort_order is not None:
        row.sort_order = int(payload.sort_order)
    if payload.is_active is not None:
        row.is_active = bool(payload.is_active)
    if key == "sensitive" and payload.level is not None:
        level = payload.level.upper()
        if level not in SENSITIVE_LEVELS:
            raise BizError(ErrorCode.BAD_REQUEST, "敏感词分级仅支持 HIGH / MEDIUM / LOW")
        row.level = level
    if key == "categories" and payload.scope is not None:
        row.scope = payload.scope
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise BizError(ErrorCode.DUPLICATE, f"该{DICT_TYPE_LABEL[key]}已存在") from exc
    db.refresh(row)
    _audit(db, operator, f"dict.{key}.update", row.id, before, _card(key, row))
    card = _card(key, row)
    card["ref_count"] = _ref_count(db, key, row.id)
    return card


def delete_entry(db: Session, operator: User, dict_type: str, row_id: int) -> dict[str, Any]:
    """停用优先：已被引用的条目只能停用（AC-08-03），未引用才允许删除。"""
    key = _normalize(dict_type)
    row = _get_row(db, key, row_id)
    refs = _ref_count(db, key, row_id)
    if refs > 0:
        raise BizError(
            ErrorCode.VALIDATION,
            f"该{DICT_TYPE_LABEL[key]}已被 {refs} 条数据引用，只能停用不能删除",
        )
    if key in ("categories", "campuses") and not row.is_active:
        raise BizError(ErrorCode.STATE_CONFLICT, "该条目已停用")
    row.is_active = False
    db.commit()
    _audit(db, operator, f"dict.{key}.disable", row.id, {"is_active": True}, {"is_active": False})
    return {"id": row.id, "is_active": False}


def sensitive_hits(db: Session, text: str) -> list[dict[str, str]]:
    """返回命中的敏感词及分级；高危由调用方直接拦截（FR-08-04）。"""
    if not text:
        return []
    rows = db.scalars(
        select(DictEntry).where(DictEntry.dict_type == "SENSITIVE", DictEntry.is_active.is_(True))
    ).all()
    lowered = text.lower()
    return [
        {"word": row.name, "level": row.level or "MEDIUM"}
        for row in rows
        if row.name and row.name.lower() in lowered
    ]


def enforce_text(db: Session, text: str) -> list[dict[str, str]]:
    """发布 / 评价 / 举报文本检测：高危直接拦截，中低危交给人工审核（命中随详情返回）。"""
    hits = sensitive_hits(db, text)
    if any(hit["level"] == "HIGH" for hit in hits):
        raise BizError(ErrorCode.VALIDATION, f"内容包含违禁词「{next(h['word'] for h in hits if h['level'] == 'HIGH')}」，请修改后重试")
    return hits
