from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import require_ready_user
from app.core.response import ApiResponse, success
from app.db.session import get_db
from app.models.user import User
from app.schemas.notification import NotificationReadRequest
from app.services import notification as notification_service

router = APIRouter(prefix="/notifications", tags=["notification"])


@router.get("", response_model=ApiResponse, summary="API-MSG-01 通知列表")
def list_notifications(
    type: str | None = Query(default=None, description="BUSINESS / SYSTEM，缺省为全部"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_ready_user),
) -> ApiResponse:
    return success(notification_service.list_for_user(db, user, type, page, page_size))


@router.get("/unread", response_model=ApiResponse, summary="API-MSG-01 未读角标")
def unread_notifications(
    db: Session = Depends(get_db),
    user: User = Depends(require_ready_user),
) -> ApiResponse:
    return success({"unread": notification_service.unread_count(db, user)})


@router.post("/read", response_model=ApiResponse, summary="API-MSG-02 标记单条或批量已读")
def read_notifications(
    payload: NotificationReadRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_ready_user),
) -> ApiResponse:
    return success(notification_service.mark_read(db, user, payload.ids))


@router.post("/read-all", response_model=ApiResponse, summary="API-MSG-02 全部已读")
def read_all_notifications(
    db: Session = Depends(get_db),
    user: User = Depends(require_ready_user),
) -> ApiResponse:
    return success(notification_service.mark_all_read(db, user))
