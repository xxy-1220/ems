from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_optional_user, require_ready_user, require_writer
from app.core.response import ApiResponse, success
from app.db.session import get_db
from app.models.user import User
from app.schemas.bid import BidAcceptRequest, BidSubmitRequest
from app.services import bid as bid_service

router = APIRouter(tags=["bid"])


@router.post("/items/{item_id}/bids", response_model=ApiResponse, status_code=201, summary="API-BID-01 提交或修改出价")
def submit_bid(
    item_id: int,
    payload: BidSubmitRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(bid_service.submit(db, user, item_id, payload))


@router.get("/items/{item_id}/bids", response_model=ApiResponse, summary="API-BID-02 出价列表（金额倒序）")
def item_bids(
    item_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    viewer: User | None = Depends(get_optional_user),
) -> ApiResponse:
    return success(bid_service.list_for_item(db, viewer, item_id, page, page_size))


@router.get("/bids/mine", response_model=ApiResponse, summary="PG-09 我的出价与订单")
def my_bids(
    status: str | None = Query(default=None, description="出价状态，多个用逗号分隔"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_ready_user),
) -> ApiResponse:
    return success(bid_service.mine(db, user, status, page, page_size))


@router.post("/bids/{bid_id}/accept", response_model=ApiResponse, summary="API-BID-03 卖家确认成交")
def accept_bid(
    bid_id: int,
    payload: BidAcceptRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(bid_service.accept(db, user, bid_id, payload.reason))
