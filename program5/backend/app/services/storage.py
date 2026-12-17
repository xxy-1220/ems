import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings


class StorageAdapter(Protocol):
    def save(self, content: bytes, suffix: str) -> str:
        """保存并返回可访问的 URL 路径（ADR-005：本地磁盘默认，S3 可切换）。"""


class LocalStorage:
    """本地磁盘：按年月分目录，文件名用 UUID，避免原始文件名泄露与冲突。"""

    def save(self, content: bytes, suffix: str) -> str:
        now = datetime.now(UTC)
        relative = Path(f"{now:%Y}/{now:%m}")
        directory = Path(get_settings().storage_local_dir) / relative
        directory.mkdir(parents=True, exist_ok=True)
        name = f"{uuid.uuid4().hex}{suffix}"
        (directory / name).write_bytes(content)
        return f"/uploads/{relative.as_posix()}/{name}"


class S3Storage:
    def save(self, content: bytes, suffix: str) -> str:
        raise RuntimeError("S3 适配器需要对象存储 SDK（boto3），待补齐 ADR 后实现")


def get_storage() -> StorageAdapter:
    backend = get_settings().storage_backend.lower()
    if backend == "local":
        return LocalStorage()
    if backend == "s3":
        return S3Storage()
    raise RuntimeError(f"未知的存储后端：{backend}")
