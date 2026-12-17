from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import require_ready_user
from app.core.response import ApiResponse, success
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import UserProfile
from app.schemas.user import UserUpdateRequest
from app.services import user as user_service

router = APIRouter(prefix="/users", tags=["user"])


@router.get("/me", response_model=ApiResponse, summary="API-USER-01 查看本人资料")
def get_me(user: User = Depends(require_ready_user)) -> ApiResponse:
    return success(UserProfile.from_user(user))


@router.patch("/me", response_model=ApiResponse, summary="API-USER-01 更新本人资料")
def update_me(
    payload: UserUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_ready_user),
) -> ApiResponse:
    updated = user_service.update_profile(db, user, payload)
    return success(UserProfile.from_user(updated))
