from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import BizError
from app.core.response import ErrorCode
from app.core.security import decode_token, password_version
from app.db.session import get_db
from app.models.user import User, UserRole, UserStatus

bearer_scheme = HTTPBearer(auto_error=False, description="Authorization: Bearer <access_token>")


def _resolve_user(token: str, db: Session) -> User:
    payload = decode_token(token, "access")
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise BizError(ErrorCode.UNAUTHORIZED) from exc
    user = db.get(User, user_id)
    if user is None or payload.get("pv") != password_version(user.password_hash):
        raise BizError(ErrorCode.TOKEN_EXPIRED, "登录状态已失效，请重新登录")
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise BizError(ErrorCode.UNAUTHORIZED)
    return _resolve_user(credentials.credentials, db)


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """公开接口（如详情、检索）需要按角色返回能力，但游客也可以访问。"""
    if credentials is None or not credentials.credentials:
        return None
    try:
        return _resolve_user(credentials.credentials, db)
    except BizError:
        return None


def require_ready_user(user: User = Depends(get_current_user)) -> User:
    """首次登录未改密时，除改密接口外一律拦截（TST-01）。"""
    if user.must_change_pwd:
        raise BizError(ErrorCode.FORBIDDEN, "请先完成首次密码修改")
    return user


def require_writer(user: User = Depends(require_ready_user)) -> User:
    """封禁账号可登录查看历史，但不能发布、认领、出价、举报（PRD 账号状态）。"""
    if user.status == UserStatus.BANNED:
        raise BizError(ErrorCode.ACCOUNT_RESTRICTED, "账号已被封禁，仅可查看历史记录")
    return user


def require_admin(user: User = Depends(require_ready_user)) -> User:
    if user.role not in (UserRole.AUDITOR, UserRole.ADMIN):
        raise BizError(ErrorCode.FORBIDDEN, "无管理端权限")
    return user


def require_super_admin(user: User = Depends(require_ready_user)) -> User:
    """字典、用户处置、审计与导出仅管理员可用（垂直越权返回 40301）。"""
    if user.role != UserRole.ADMIN:
        raise BizError(ErrorCode.FORBIDDEN, "仅管理员可执行该操作")
    return user
