from fastapi import APIRouter

from app.core.config import get_settings
from app.core.response import ApiResponse, success

router = APIRouter()


@router.get("/healthz", response_model=ApiResponse, summary="健康检查")
def healthz() -> ApiResponse:
    settings = get_settings()
    return success({"status": "ok", "env": settings.env, "version": settings.version})
