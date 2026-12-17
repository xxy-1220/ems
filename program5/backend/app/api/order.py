from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import require_ready_user, require_writer
from app.core.response import ApiResponse, success
from app.db.session import get_db
from app.models.user import User
from app.schemas.order import OrderCancelRequest, OrderConfirmRequest
from app.schemas.review import ReviewCreateRequest
from app.services import order as order_service
from app.services import review as review_service

router = APIRouter(tags=["order"])


@router.get("/orders/mine", response_model=ApiResponse, summary="API-ORDER-01 我的订单")
def my_orders(
    role: str = Query(default="all", description="all / buyer / seller"),
    status: str | None = Query(default=None, description="订单状态，多个用逗号分隔"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_ready_user),
) -> ApiResponse:
    return success(order_service.mine(db, user, role, status, page, page_size))


@router.get("/orders/{order_id}", response_model=ApiResponse, summary="API-ORDER-02 订单详情")
def order_detail(
    order_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_ready_user),
) -> ApiResponse:
    return success(order_service.detail(db, user, order_id))


@router.post("/orders/{order_id}/confirm", response_model=ApiResponse, summary="API-ORDER-03 确认收货或交付")
def confirm_order(
    order_id: int,
    payload: OrderConfirmRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(order_service.confirm(db, user, order_id, payload.action))


@router.post("/orders/{order_id}/cancel", response_model=ApiResponse, summary="API-ORDER-04 取消预订（触发顺延）")
def cancel_order(
    order_id: int,
    payload: OrderCancelRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(order_service.cancel(db, user, order_id, payload.reason))


@router.post("/orders/{order_id}/review", response_model=ApiResponse, status_code=201, summary="API-ORDER-05 交易评价")
def review_order(
    order_id: int,
    payload: ReviewCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(review_service.create(db, user, order_id, payload))
