import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import bcrypt
import jwt

from app.core.config import get_settings
from app.core.errors import BizError
from app.core.response import ErrorCode

TokenType = Literal["access", "refresh"]


def hash_password(raw: str) -> str:
    rounds = get_settings().bcrypt_rounds
    return bcrypt.hashpw(raw.encode("utf-8"), bcrypt.gensalt(rounds=rounds)).decode("utf-8")


def verify_password(raw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(raw.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


_ANSWER_SALT = "campus-lost-found::verify-answer::v1"


def hash_answer(raw: str) -> str:
    """认领验证答案只比对不回显：SHA-256 加固定盐（架构 8.4）。"""
    return hashlib.sha256(f"{_ANSWER_SALT}:{raw.strip()}".encode("utf-8")).hexdigest()


def verify_answer(raw: str, hashed: str) -> bool:
    return hmac.compare_digest(hash_answer(raw), hashed)


def password_version(password_hash: str) -> str:
    """改密后密文变化 => pv 变化 => 旧令牌自动失效（PRD：改密后其他设备登录态失效）。"""
    return hashlib.sha256(password_hash.encode("utf-8")).hexdigest()[:16]


def _secret_for(token_type: TokenType) -> str:
    settings = get_settings()
    return settings.jwt_secret if token_type == "access" else settings.jwt_refresh_secret


def create_token(subject: str, role: str, pv: str, token_type: TokenType) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    if token_type == "access":
        expire = now + timedelta(minutes=settings.access_token_expire_minutes)
    else:
        expire = now + timedelta(days=settings.refresh_token_expire_days)
    payload = {
        "sub": subject,
        "role": role,
        "pv": pv,
        "typ": token_type,
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, _secret_for(token_type), algorithm=settings.jwt_algorithm)


def decode_token(token: str, expect: TokenType) -> dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(token, _secret_for(expect), algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise BizError(ErrorCode.TOKEN_EXPIRED) from exc
    except jwt.InvalidTokenError as exc:
        raise BizError(ErrorCode.UNAUTHORIZED) from exc
    if payload.get("typ") != expect:
        raise BizError(ErrorCode.UNAUTHORIZED, "令牌类型不匹配")
    return payload
