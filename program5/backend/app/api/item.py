from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_optional_user, require_ready_user, require_writer
from app.core.errors import BizError
from app.core.response import ApiResponse, ErrorCode, success
from app.db.session import get_db
from app.models.item import ItemStatus, ItemType
from app.models.user import User
from app.schemas.item import ItemActionRequest, ItemUpsertRequest
from app.services import item as item_service

router = APIRouter(prefix="/items", tags=["item"])


def _parse_statuses(raw: str | None) -> list[ItemStatus] | None:
    if not raw:
        return None
    result: list[ItemStatus] = []
    for part in raw.split(","):
        value = part.strip().upper()
        if not value:
            continue
        try:
            result.append(ItemStatus(value))
        except ValueError as exc:
            raise BizError(ErrorCode.BAD_REQUEST, f"未知的状态：{value}") from exc
    return result or None


@router.post("", response_model=ApiResponse, status_code=201, summary="API-ITEM-01 创建草稿或提交审核")
def create_item(
    payload: ItemUpsertRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(item_service.create(db, user, payload))


@router.get("/mine", response_model=ApiResponse, summary="API-ITEM-04 我的发布")
def my_items(
    status: str | None = Query(default=None, description="状态过滤，多个用逗号分隔"),
    type: ItemType | None = Query(default=None, description="信息类型"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_ready_user),
) -> ApiResponse:
    return success(item_service.mine(db, user, _parse_statuses(status), type, page, page_size))


@router.get("/{item_id}", response_model=ApiResponse, summary="API-ITEM-02 信息详情")
def item_detail(
    item_id: int,
    db: Session = Depends(get_db),
    viewer: User | None = Depends(get_optional_user),
) -> ApiResponse:
    return success(item_service.detail(db, viewer, item_id))


@router.patch("/{item_id}", response_model=ApiResponse, summary="API-ITEM-03 编辑（回待审核）")
def update_item(
    item_id: int,
    payload: ItemUpsertRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(item_service.update(db, user, item_id, payload))


@router.post("/{item_id}/offline", response_model=ApiResponse, summary="API-ITEM-05 下架")
def offline_item(
    item_id: int,
    payload: ItemActionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(item_service.offline(db, user, item_id, payload.reason))


@router.post("/{item_id}/close", response_model=ApiResponse, summary="API-ITEM-05 关闭")
def close_item(
    item_id: int,
    payload: ItemActionRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(item_service.close(db, user, item_id, payload.reason))


@router.post("/{item_id}/repost", response_model=ApiResponse, summary="API-ITEM-05 重新发布")
def repost_item(
    item_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(item_service.repost(db, user, item_id))


@router.post("/{item_id}/withdraw", response_model=ApiResponse, summary="撤回待审核为草稿")
def withdraw_item(
    item_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(item_service.withdraw(db, user, item_id))


@router.delete("/{item_id}", response_model=ApiResponse, summary="删除草稿 / 驳回 / 过期信息")
def delete_item(
    item_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(item_service.remove(db, user, item_id))
