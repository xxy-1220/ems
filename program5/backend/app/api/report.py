from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import require_ready_user, require_writer
from app.core.errors import BizError
from app.core.response import ApiResponse, ErrorCode, success
from app.db.session import get_db
from app.models.report import ReportTargetType
from app.models.user import User
from app.schemas.report import ReportCreateRequest
from app.services import report as report_service

router = APIRouter(prefix="/reports", tags=["report"])


@router.post("", response_model=ApiResponse, status_code=201, summary="API-REPORT-01 提交举报")
def submit_report(
    payload: ReportCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_writer),
) -> ApiResponse:
    return success(report_service.submit(db, user, payload))


@router.get("/mine", response_model=ApiResponse, summary="PG-11 我的举报（详情页标记已举报）")
def my_reports(
    target_type: str,
    target_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_ready_user),
) -> ApiResponse:
    try:
        target = ReportTargetType(target_type.strip().upper())
    except ValueError as exc:
        raise BizError(ErrorCode.BAD_REQUEST, "target_type 仅支持 ITEM / USER") from exc
    return success(report_service.mine_for_target(db, user, target, target_id))
