from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import require_ready_user, require_writer
from app.core.response import ApiResponse, success
from app.db.session import get_db
from app.models.user import User
from app.services import favorite as favorite_service

router = APIRouter(tags=["favorite"])


@router.get("/favorites", response_model=ApiResponse, summary="PG-07 我的收藏")
def my_favorites(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_ready_user),
) -> ApiResponse:
    return success(favorite_service.mine(db, user, page, page_size))


@router.post("/items/{item_id}/favorite", response_model=ApiResponse, summary="PG-04 收藏 / 取消收藏")
def toggle_favorite(
    item_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(favorite_service.toggle(db, user, item_id))
