import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.crypto import decrypt_phone, encrypt_phone, phone_tail
from app.core.errors import BizError
from app.core.response import ErrorCode
from app.core.security import verify_password
from app.models.reference import Campus
from app.models.user import User
from app.schemas.user import UserUpdateRequest

_NICKNAME_PATTERN = re.compile(r"^[\u4e00-\u9fa5A-Za-z0-9_]{2,16}$")


def _validate_nickname(nickname: str, user: User) -> str:
    value = nickname.strip()
    if not _NICKNAME_PATTERN.fullmatch(value):
        raise BizError(ErrorCode.BAD_REQUEST, "昵称仅支持中英文、数字与下划线，长度 2—16 字")
    if value == user.student_no:
        raise BizError(ErrorCode.BAD_REQUEST, "昵称不能使用学号")
    if value == decrypt_phone(user.phone):
        raise BizError(ErrorCode.BAD_REQUEST, "昵称不能使用手机号")
    return value


def _validate_avatar(avatar_url: str) -> str:
    value = avatar_url.strip()
    if not value:
        return ""
    if value.startswith("/uploads/") or value.startswith("http://") or value.startswith("https://"):
        return value
    raise BizError(ErrorCode.BAD_REQUEST, "头像地址不合法")


def update_profile(db: Session, user: User, payload: UserUpdateRequest) -> User:
    """API-USER-01：维护昵称、头像、学院、年级、常驻校区与手机号。"""
    if payload.nickname is not None:
        user.nickname = _validate_nickname(payload.nickname, user)

    if payload.avatar_url is not None:
        user.avatar_url = _validate_avatar(payload.avatar_url) or None

    if payload.college is not None:
        college = payload.college.strip()
        if not 2 <= len(college) <= 50:
            raise BizError(ErrorCode.BAD_REQUEST, "学院名称长度需为 2—50 字")
        user.college = college

    if payload.grade is not None:
        grade = payload.grade.strip()
        if not 2 <= len(grade) <= 20:
            raise BizError(ErrorCode.BAD_REQUEST, "年级长度需为 2—20 字")
        user.grade = grade

    if payload.campus_id is not None:
        campus = db.get(Campus, payload.campus_id)
        if campus is None or not campus.is_active:
            raise BizError(ErrorCode.BAD_REQUEST, "所选校区不存在或已停用")
        user.campus_id = payload.campus_id

    if payload.phone is not None and payload.phone != decrypt_phone(user.phone):
        # 无短信网关，改用当前密码做二次验证
        if not payload.password or not verify_password(payload.password, user.password_hash):
            raise BizError(ErrorCode.BAD_REQUEST, "修改手机号需输入当前密码验证")
        encrypted = encrypt_phone(payload.phone)
        exists = db.scalar(select(User.id).where(User.phone == encrypted, User.id != user.id))
        if exists is not None:
            raise BizError(ErrorCode.DUPLICATE, "该手机号已被其他账号绑定")
        user.phone = encrypted
        user.phone_tail = phone_tail(payload.phone)

    db.add(user)
    db.commit()
    return user
