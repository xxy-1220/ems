from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.deps import require_admin, require_super_admin
from app.core.response import ApiResponse, success
from app.core.timeutil import utcnow
from app.db.session import get_db
from app.models.user import User
from app.schemas.admin import (
    DictCreateRequest,
    DictUpdateRequest,
    ItemReviewRequest,
    ReportHandleRequest,
    UserBanRequest,
    UserCreateRequest,
    UserUnbanRequest,
)
from app.services import admin as admin_service
from app.services import dict as dict_service
from app.services import report as report_service
from app.services import stats as stats_service

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/dashboard", response_model=ApiResponse, summary="管理端概览角标")
def dashboard(
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> ApiResponse:
    return success(admin_service.dashboard_stats(db))


@router.get("/items/pending", response_model=ApiResponse, summary="API-ADMIN-01 待审列表")
def pending_items(
    type: str | None = Query(default=None, description="LOST / FOUND / SALE"),
    keyword: str | None = Query(default=None, max_length=40),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> ApiResponse:
    return success(admin_service.pending_items(db, type, keyword, page, page_size))


@router.post("/items/{item_id}/review", response_model=ApiResponse, summary="API-ADMIN-02 通过或驳回")
def review_item(
    item_id: int,
    payload: ItemReviewRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> ApiResponse:
    return success(
        admin_service.review_item(db, user, item_id, payload.action, payload.reason_code, payload.note)
    )


@router.get("/users", response_model=ApiResponse, summary="API-ADMIN-03 用户检索")
def list_users(
    keyword: str | None = Query(default=None, max_length=40),
    status: str | None = Query(default=None, description="ACTIVE / LIMITED / BANNED"),
    sort: str | None = Query(default=None, description="violation 按违规次数倒序"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_super_admin),
) -> ApiResponse:
    return success(admin_service.list_users(db, keyword, status, sort, page, page_size))


@router.post("/users", response_model=ApiResponse, status_code=201, summary="API-ADMIN-03 管理员开户")
def create_user(
    payload: UserCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_super_admin),
) -> ApiResponse:
    return success(admin_service.create_user(db, user, payload))


@router.get("/users/{user_id}", response_model=ApiResponse, summary="PG-15 用户详情")
def user_detail(
    user_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_super_admin),
) -> ApiResponse:
    return success(admin_service.user_detail(db, user_id))


@router.post("/users/{user_id}/ban", response_model=ApiResponse, summary="API-ADMIN-03 封禁")
def ban_user(
    user_id: int,
    payload: UserBanRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_super_admin),
) -> ApiResponse:
    return success(admin_service.ban_user(db, user, user_id, payload.reason, payload.until))


@router.post("/users/{user_id}/unban", response_model=ApiResponse, summary="API-ADMIN-03 解封")
def unban_user(
    user_id: int,
    payload: UserUnbanRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_super_admin),
) -> ApiResponse:
    return success(admin_service.unban_user(db, user, user_id, payload.reason))


@router.post("/users/{user_id}/reset-password", response_model=ApiResponse, summary="API-ADMIN-03 重置密码")
def reset_password(
    user_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_super_admin),
) -> ApiResponse:
    return success(admin_service.reset_password(db, user, user_id))


@router.get("/reports", response_model=ApiResponse, summary="API-ADMIN-04 工单列表")
def list_reports(
    status: str | None = Query(default=None),
    target_type: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> ApiResponse:
    return success(report_service.list_for_admin(db, status, target_type, page, page_size))


@router.post("/reports/{report_id}/accept", response_model=ApiResponse, summary="API-ADMIN-04 受理工单")
def accept_report(
    report_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> ApiResponse:
    return success(report_service.accept(db, user, report_id))


@router.post("/reports/{report_id}/handle", response_model=ApiResponse, summary="API-ADMIN-04 处置工单")
def handle_report(
    report_id: int,
    payload: ReportHandleRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> ApiResponse:
    return success(report_service.handle(db, user, report_id, payload))


@router.get("/dict/{dict_type}", response_model=ApiResponse, summary="API-ADMIN-05 字典列表")
def list_dict(
    dict_type: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_super_admin),
) -> ApiResponse:
    return success(dict_service.list_entries(db, dict_type))


@router.post("/dict/{dict_type}", response_model=ApiResponse, status_code=201, summary="API-ADMIN-05 新增字典项")
def create_dict(
    dict_type: str,
    payload: DictCreateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_super_admin),
) -> ApiResponse:
    return success(dict_service.create_entry(db, user, dict_type, payload))


@router.patch("/dict/{dict_type}/{row_id}", response_model=ApiResponse, summary="API-ADMIN-05 编辑字典项")
def update_dict(
    dict_type: str,
    row_id: int,
    payload: DictUpdateRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_super_admin),
) -> ApiResponse:
    return success(dict_service.update_entry(db, user, dict_type, row_id, payload))


@router.delete("/dict/{dict_type}/{row_id}", response_model=ApiResponse, summary="API-ADMIN-05 停用 / 删除字典项")
def delete_dict(
    dict_type: str,
    row_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_super_admin),
) -> ApiResponse:
    return success(dict_service.delete_entry(db, user, dict_type, row_id))


@router.get("/audit-logs", response_model=ApiResponse, summary="API-ADMIN-06 审计日志")
def audit_logs(
    operator_id: int | None = Query(default=None),
    date_from: datetime | None = Query(default=None, alias="from"),
    date_to: datetime | None = Query(default=None, alias="to"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_super_admin),
) -> ApiResponse:
    return success(admin_service.audit_logs(db, operator_id, date_from, date_to, page, page_size))


@router.get("/stats/overview", response_model=ApiResponse, summary="API-STAT-01 核心指标")
def stats_overview(
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    campus_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
) -> ApiResponse:
    return success(stats_service.overview(db, date_from, date_to, campus_id))


@router.get("/stats/export", summary="API-STAT-02 明细导出 CSV")
def stats_export(
    type: str = Query(default="items", description="items / orders / reports"),
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    campus_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(require_super_admin),
) -> Response:
    content = stats_service.export_csv(db, type, date_from, date_to, campus_id)
    admin_service.audit(
        db,
        user,
        "stats.export",
        "export",
        None,
        None,
        {"type": type, "from": date_from, "to": date_to},
    )
    db.commit()
    filename = quote(f"{type}-{utcnow():%Y%m%d%H%M}.csv")
    return Response(
        content="\ufeff" + content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )
