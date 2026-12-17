from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.response import ApiResponse, success
from app.db.session import get_db
from app.services import search as search_service

router = APIRouter(prefix="/search", tags=["search"])


@router.get("/items", response_model=ApiResponse, summary="API-SEARCH-01 检索与筛选")
def search_items(
    q: str | None = Query(default=None, description="关键词，匹配标题、描述与地点"),
    type: str | None = Query(default=None, description="信息类型，多个用逗号分隔"),
    category_id: str | None = Query(default=None, description="分类 ID，多个用逗号分隔"),
    campus_id: int | None = Query(default=None, ge=1),
    time_range: str | None = Query(default=None, description="3d / 7d / 30d / custom"),
    time_from: datetime | None = Query(default=None, description="自定义时间范围起"),
    time_to: datetime | None = Query(default=None, description="自定义时间范围止"),
    price_min: Decimal | None = Query(default=None, ge=0),
    price_max: Decimal | None = Query(default=None, ge=0),
    condition: str | None = Query(default=None, description="成色，多个用逗号分隔"),
    status: str | None = Query(default=None, description="状态，多个用逗号分隔，仅限对外可见状态"),
    sort: str | None = Query(default=None, description="latest / expiring / price_asc / price_desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> ApiResponse:
    return success(
        search_service.items(
            db,
            keyword=q,
            types=type,
            category_id=category_id,
            campus_id=campus_id,
            time_range=time_range,
            time_from=time_from,
            time_to=time_to,
            price_min=price_min,
            price_max=price_max,
            condition=condition,
            status=status,
            sort=sort,
            page=page,
            page_size=page_size,
        )
    )
