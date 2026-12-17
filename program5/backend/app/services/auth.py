import re
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BizError
from app.core.ratelimit import login_failure_lock, login_rate_limiter
from app.core.response import ErrorCode
from app.core.security import (
    create_token,
    decode_token,
    hash_password,
    password_version,
    verify_password,
)
from app.models.user import User

_PASSWORD_LETTER = re.compile(r"[A-Za-z]")
_PASSWORD_DIGIT = re.compile(r"\d")


@dataclass(frozen=True)
class IssuedTokens:
    access_token: str
    refresh_token: str
    expires_in: int


def _issue_tokens(user: User) -> IssuedTokens:
    settings = get_settings()
    pv = password_version(user.password_hash)
    return IssuedTokens(
        access_token=create_token(str(user.id), user.role.value, pv, "access"),
        refresh_token=create_token(str(user.id), user.role.value, pv, "refresh"),
        expires_in=settings.access_token_expire_minutes * 60,
    )


def _locked_message(remaining: int) -> str:
    minutes = max(1, (remaining + 59) // 60)
    return f"密码错误次数过多，账号已锁定，请 {minutes} 分钟后重试"


def login(db: Session, student_no: str, password: str, client_ip: str) -> tuple[User, IssuedTokens]:
    """API-AUTH-01：学号密码登录。

    学号不存在与密码错误统一返回 40101，避免枚举账号；连续失败锁定 10 分钟。
    """
    guard = login_failure_lock()
    remaining = guard.lock_remaining(student_no)
    if remaining > 0:
        raise BizError(ErrorCode.RATE_LIMITED, _locked_message(remaining))

    if not login_rate_limiter().allow(f"login:{client_ip}"):
        raise BizError(ErrorCode.RATE_LIMITED, "登录过于频繁，请稍后再试")

    user = db.scalar(select(User).where(User.student_no == student_no))
    if user is None or not verify_password(password, user.password_hash):
        guard.record_failure(student_no)
        raise BizError(ErrorCode.UNAUTHORIZED, "学号或密码不正确")

    guard.clear(student_no)
    user.last_login_at = datetime.now(UTC).replace(tzinfo=None)
    db.add(user)
    db.commit()
    return user, _issue_tokens(user)


def validate_new_password(new_password: str, user: User, old_password: str) -> None:
    settings = get_settings()
    if not settings.password_min_length <= len(new_password) <= settings.password_max_length:
        raise BizError(
            ErrorCode.BAD_REQUEST,
            f"新密码长度需为 {settings.password_min_length}—{settings.password_max_length} 位",
        )
    if not _PASSWORD_LETTER.search(new_password) or not _PASSWORD_DIGIT.search(new_password):
        raise BizError(ErrorCode.BAD_REQUEST, "新密码需同时包含字母和数字")
    if new_password == old_password:
        raise BizError(ErrorCode.BAD_REQUEST, "新密码不能与原密码相同")
    if new_password == user.student_no:
        raise BizError(ErrorCode.BAD_REQUEST, "新密码不能使用学号")


def change_password(db: Session, user: User, old_password: str, new_password: str) -> None:
    """API-AUTH-02：首次改密与主动改密；改密后旧令牌的 pv 失效。"""
    if not verify_password(old_password, user.password_hash):
        raise BizError(ErrorCode.UNAUTHORIZED, "原密码不正确")
    validate_new_password(new_password, user, old_password)

    user.password_hash = hash_password(new_password)
    user.must_change_pwd = False
    db.add(user)
    db.commit()


def refresh_access_token(db: Session, refresh_token: str) -> tuple[str, int]:
    """API-AUTH-03：用 refresh_token 换新 access_token（refresh 仍按 7 天有效）。"""
    payload = decode_token(refresh_token, "refresh")
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise BizError(ErrorCode.UNAUTHORIZED) from exc
    user = db.get(User, user_id)
    if user is None or payload.get("pv") != password_version(user.password_hash):
        raise BizError(ErrorCode.TOKEN_EXPIRED, "登录状态已失效，请重新登录")
    tokens = _issue_tokens(user)
    return tokens.access_token, tokens.expires_in
