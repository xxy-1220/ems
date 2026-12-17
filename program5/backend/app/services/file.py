import io

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings
from app.core.errors import BizError
from app.core.ratelimit import upload_rate_limiter
from app.core.response import ErrorCode
from app.services.storage import get_storage

ALLOWED_SCENES = {"item", "avatar", "evidence"}
MAX_SIDE = 1600
# 只接受 jpg/png/webp（PRD FR-02-03），格式由 Pillow 嗅探，不信任扩展名与 Content-Type
_FORMAT_SUFFIX = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
_FORMAT_SAVE = {"JPEG": "JPEG", "PNG": "PNG", "WEBP": "WEBP"}


def _open(content: bytes) -> tuple[str, Image.Image]:
    try:
        with Image.open(io.BytesIO(content)) as probe:
            image_format = probe.format or ""
            probe.verify()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise BizError(ErrorCode.BAD_REQUEST, "仅支持 jpg、png、webp 格式图片") from exc
    if image_format not in _FORMAT_SUFFIX:
        raise BizError(ErrorCode.BAD_REQUEST, "仅支持 jpg、png、webp 格式图片")
    with Image.open(io.BytesIO(content)) as source:
        # 重编码可去掉 EXIF 等元数据（架构 8.4：图片重编码去元数据）
        image = ImageOps.exif_transpose(source)
        if image.mode not in ("RGB", "RGBA"):
            image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
        if image_format == "JPEG" and image.mode != "RGB":
            image = image.convert("RGB")
        return image_format, image.copy()


def save_image(user_id: int, scene: str, content: bytes) -> dict[str, int | str]:
    """API-FILE-01：校验格式与大小，压缩到长边 1600px 后落盘。"""
    if scene not in ALLOWED_SCENES:
        raise BizError(ErrorCode.BAD_REQUEST, "上传场景不合法")
    if not upload_rate_limiter().allow(f"upload:{user_id}"):
        raise BizError(ErrorCode.RATE_LIMITED, "上传过于频繁，请稍后再试")

    settings = get_settings()
    if not content:
        raise BizError(ErrorCode.BAD_REQUEST, "上传文件为空")
    if len(content) > settings.upload_max_mb * 1024 * 1024:
        raise BizError(ErrorCode.BAD_REQUEST, f"图片不能超过 {settings.upload_max_mb}MB")

    image_format, image = _open(content)
    image.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)

    buffer = io.BytesIO()
    save_kwargs: dict[str, object] = {"optimize": True}
    if image_format in ("JPEG", "WEBP"):
        save_kwargs["quality"] = 85
    image.save(buffer, format=_FORMAT_SAVE[image_format], **save_kwargs)

    url = get_storage().save(buffer.getvalue(), _FORMAT_SUFFIX[image_format])
    return {"url": url, "width": image.width, "height": image.height}
