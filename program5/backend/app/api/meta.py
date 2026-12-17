from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.response import ApiResponse, success
from app.db.session import get_db
from app.models.reference import Campus, Category

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("/dictionaries", response_model=ApiResponse, summary="字典：校区与分类（公开）")
def dictionaries(db: Session = Depends(get_db)) -> ApiResponse:
    campuses = db.scalars(
        select(Campus).where(Campus.is_active.is_(True)).order_by(Campus.sort_order, Campus.id)
    ).all()
    categories = db.scalars(
        select(Category).where(Category.is_active.is_(True)).order_by(Category.sort_order, Category.id)
    ).all()
    return success(
        {
            "campuses": [{"id": item.id, "name": item.name} for item in campuses],
            "categories": [{"id": item.id, "name": item.name, "scope": item.scope} for item in categories],
        }
    )
