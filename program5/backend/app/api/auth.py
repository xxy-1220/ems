from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.response import ApiResponse, success
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
    RefreshRequest,
    RefreshResponse,
    UserProfile,
)
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Real-IP")
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


@router.post("/login", response_model=ApiResponse, summary="API-AUTH-01 学号密码登录")
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> ApiResponse:
    user, tokens = auth_service.login(db, payload.student_no, payload.password, _client_ip(request))
    data = LoginResponse(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        expires_in=tokens.expires_in,
        must_change_pwd=user.must_change_pwd,
        user=UserProfile.from_user(user),
    )
    return success(data)


@router.post("/change-password", response_model=ApiResponse, summary="API-AUTH-02 首次改密与主动改密")
def change_password(
    payload: ChangePasswordRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ApiResponse:
    auth_service.change_password(db, user, payload.old_password, payload.new_password)
    return success({"must_change_pwd": False})


@router.post("/refresh", response_model=ApiResponse, summary="API-AUTH-03 刷新令牌")
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)) -> ApiResponse:
    access_token, expires_in = auth_service.refresh_access_token(db, payload.refresh_token)
    return success(RefreshResponse(access_token=access_token, expires_in=expires_in))
