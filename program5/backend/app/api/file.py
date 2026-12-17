from fastapi import APIRouter, Depends, File, Form, UploadFile

from app.core.deps import require_writer
from app.core.response import ApiResponse, success
from app.models.user import User
from app.services import file as file_service

router = APIRouter(prefix="/files", tags=["file"])


@router.post("/images", response_model=ApiResponse, summary="API-FILE-01 图片上传与压缩")
async def upload_image(
    file: UploadFile = File(...),
    scene: str = Form(default="item"),
    user: User = Depends(require_writer),
) -> ApiResponse:
    content = await file.read()
    return success(file_service.save_image(user.id, scene, content))
