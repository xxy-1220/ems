from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import require_ready_user, require_writer
from app.core.response import ApiResponse, success
from app.db.session import get_db
from app.models.user import User
from app.schemas.claim import ClaimCreateRequest, ClaimHandoverRequest, ClaimRejectRequest
from app.services import claim as claim_service

router = APIRouter(tags=["claim"])


@router.post("/items/{item_id}/claims", response_model=ApiResponse, status_code=201, summary="API-CLAIM-01 提交认领申请")
def apply_claim(
    item_id: int,
    payload: ClaimCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(claim_service.apply(db, user, item_id, payload))


@router.get("/items/{item_id}/claims", response_model=ApiResponse, summary="API-CLAIM-02 发布者查看申请列表")
def item_claims(
    item_id: int,
    status: str | None = Query(default=None, description="申请状态，多个用逗号分隔"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_ready_user),
) -> ApiResponse:
    return success(claim_service.list_for_item(db, user, item_id, status, page, page_size))


@router.get("/claims/mine", response_model=ApiResponse, summary="PG-08 我的认领")
def my_claims(
    status: str | None = Query(default=None, description="申请状态，多个用逗号分隔"),
    item_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_ready_user),
) -> ApiResponse:
    return success(claim_service.mine(db, user, status, item_id, page, page_size))


@router.post("/claims/{claim_id}/approve", response_model=ApiResponse, summary="API-CLAIM-03 通过认领申请")
def approve_claim(
    claim_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(claim_service.approve(db, user, claim_id))


@router.post("/claims/{claim_id}/reject", response_model=ApiResponse, summary="API-CLAIM-03 驳回认领申请")
def reject_claim(
    claim_id: int,
    payload: ClaimRejectRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(claim_service.reject(db, user, claim_id, payload.reason))


@router.post("/claims/{claim_id}/withdraw", response_model=ApiResponse, summary="API-CLAIM-04 撤回认领申请")
def withdraw_claim(
    claim_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(claim_service.withdraw(db, user, claim_id))


@router.post("/claims/{claim_id}/handover", response_model=ApiResponse, summary="API-CLAIM-04 交接确认")
def confirm_handover(
    claim_id: int,
    payload: ClaimHandoverRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(claim_service.handover(db, user, claim_id, payload))
