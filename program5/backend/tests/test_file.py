import io
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import get_settings
from app.models.user import UserStatus
from tests.conftest import SeededUser


def _login(client: TestClient, user: SeededUser) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"student_no": user.student_no, "password": user.password})
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _image_bytes(image_format: str, size: tuple[int, int] = (2000, 1200)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (31, 56, 100)).save(buffer, format=image_format)
    return buffer.getvalue()


def _upload(client: TestClient, headers: dict[str, str], content: bytes, name: str = "a.png", scene: str = "item"):
    return client.post(
        "/api/v1/files/images",
        headers=headers,
        files={"file": (name, content, "image/png")},
        data={"scene": scene},
    )


@pytest.fixture()
def storage_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(get_settings(), "storage_local_dir", str(tmp_path))
    return tmp_path


def test_upload_png_is_resized_and_stored(
    client: TestClient, user_factory: Callable[..., SeededUser], storage_dir: Path
) -> None:
    headers = _login(client, user_factory())
    resp = _upload(client, headers, _image_bytes("PNG"))

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["url"].startswith("/uploads/")
    assert (data["width"], data["height"]) == (1600, 960)

    stored = storage_dir / data["url"].removeprefix("/uploads/")
    assert stored.is_file()
    with Image.open(stored) as image:
        assert image.size == (1600, 960)


def test_upload_webp_and_jpeg_are_accepted(
    client: TestClient, user_factory: Callable[..., SeededUser], storage_dir: Path
) -> None:
    headers = _login(client, user_factory())
    webp = _upload(client, headers, _image_bytes("WEBP"), name="a.webp")
    assert webp.status_code == 200
    assert webp.json()["data"]["url"].endswith(".webp")

    jpeg = _upload(client, headers, _image_bytes("JPEG", (800, 600)), name="a.jpg")
    assert jpeg.status_code == 200
    assert (jpeg.json()["data"]["width"], jpeg.json()["data"]["height"]) == (800, 600)


def test_upload_rejects_unsupported_format(
    client: TestClient, user_factory: Callable[..., SeededUser], storage_dir: Path
) -> None:
    headers = _login(client, user_factory())

    text = _upload(client, headers, b"not an image", name="a.txt")
    assert text.status_code == 400
    assert text.json()["code"] == 40001

    gif = _upload(client, headers, _image_bytes("GIF"), name="a.gif")
    assert gif.status_code == 400


def test_upload_rejects_oversize(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    storage_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    headers = _login(client, user_factory())
    monkeypatch.setattr(get_settings(), "upload_max_mb", 0)
    resp = _upload(client, headers, _image_bytes("PNG", (10, 10)))
    assert resp.status_code == 400
    assert "MB" in resp.json()["message"]


def test_upload_requires_login_and_valid_scene(
    client: TestClient, user_factory: Callable[..., SeededUser], storage_dir: Path
) -> None:
    anonymous = client.post(
        "/api/v1/files/images",
        files={"file": ("a.png", _image_bytes("PNG", (10, 10)), "image/png")},
    )
    assert anonymous.status_code == 401

    headers = _login(client, user_factory())
    bad_scene = _upload(client, headers, _image_bytes("PNG", (10, 10)), scene="unknown")
    assert bad_scene.status_code == 400

    banned = user_factory(status=UserStatus.BANNED)
    restricted = _upload(client, _login(client, banned), _image_bytes("PNG", (10, 10)))
    assert restricted.status_code == 403
    assert restricted.json()["code"] == 40302
