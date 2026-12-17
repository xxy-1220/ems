from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.crypto import decrypt_phone
from app.models.reference import Campus
from app.models.user import User
from tests.conftest import SeededUser


def _headers(client: TestClient, user: SeededUser) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"student_no": user.student_no, "password": user.password})
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _add_campus(session_factory: sessionmaker[Session], name: str = "主校区") -> int:
    with session_factory() as session:
        campus = Campus(name=name, sort_order=1)
        session.add(campus)
        session.commit()
        return campus.id


def test_get_me_returns_masked_profile(
    client: TestClient, user_factory: Callable[..., SeededUser]
) -> None:
    user = user_factory()
    resp = client.get("/api/v1/users/me", headers=_headers(client, user))

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["student_no"] == user.student_no
    assert data["phone_masked"].startswith("****")
    assert data["nickname"]


def test_get_me_requires_login(client: TestClient) -> None:
    resp = client.get("/api/v1/users/me")
    assert resp.status_code == 401
    assert resp.json()["code"] == 40101


def test_get_me_blocked_before_password_change(
    client: TestClient, user_factory: Callable[..., SeededUser]
) -> None:
    user = user_factory(must_change_pwd=True)
    resp = client.get("/api/v1/users/me", headers=_headers(client, user))
    assert resp.status_code == 403
    assert resp.json()["code"] == 40301


def test_update_profile_basic_fields(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
) -> None:
    user = user_factory()
    campus_id = _add_campus(session_factory)
    resp = client.patch(
        "/api/v1/users/me",
        headers=_headers(client, user),
        json={"nickname": "小明同学", "college": "软件学院", "grade": "2024", "campus_id": campus_id},
    )

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["nickname"] == "小明同学"
    assert data["college"] == "软件学院"
    assert data["grade"] == "2024"
    assert data["campus_id"] == campus_id


def test_nickname_length_and_charset(
    client: TestClient, user_factory: Callable[..., SeededUser]
) -> None:
    user = user_factory()
    headers = _headers(client, user)

    too_short = client.patch("/api/v1/users/me", headers=headers, json={"nickname": "明"})
    assert too_short.status_code == 422

    too_long = client.patch("/api/v1/users/me", headers=headers, json={"nickname": "很" * 17})
    assert too_long.status_code == 422

    bad_chars = client.patch("/api/v1/users/me", headers=headers, json={"nickname": "小明!"})
    assert bad_chars.status_code == 400
    assert bad_chars.json()["code"] == 40001


def test_nickname_cannot_be_student_no_or_phone(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
) -> None:
    user = user_factory()
    headers = _headers(client, user)

    as_student_no = client.patch("/api/v1/users/me", headers=headers, json={"nickname": user.student_no})
    assert as_student_no.status_code == 400
    assert as_student_no.json()["code"] == 40001

    with session_factory() as session:
        plain_phone = decrypt_phone(session.get(User, user.id).phone)
    as_phone = client.patch("/api/v1/users/me", headers=headers, json={"nickname": plain_phone})
    assert as_phone.status_code == 400
    assert as_phone.json()["code"] == 40001


def test_update_campus_must_exist(
    client: TestClient, user_factory: Callable[..., SeededUser]
) -> None:
    user = user_factory()
    resp = client.patch("/api/v1/users/me", headers=_headers(client, user), json={"campus_id": 999})
    assert resp.status_code == 400
    assert resp.json()["code"] == 40001


def test_avatar_url_must_be_upload_path(
    client: TestClient, user_factory: Callable[..., SeededUser]
) -> None:
    user = user_factory()
    headers = _headers(client, user)

    bad = client.patch("/api/v1/users/me", headers=headers, json={"avatar_url": "javascript:alert(1)"})
    assert bad.status_code == 400
    assert bad.json()["code"] == 40001

    ok = client.patch("/api/v1/users/me", headers=headers, json={"avatar_url": "/uploads/2026/a.webp"})
    assert ok.status_code == 200
    assert ok.json()["data"]["avatar_url"] == "/uploads/2026/a.webp"


def test_change_phone_requires_password_and_uniqueness(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
) -> None:
    user = user_factory()
    other = user_factory()
    headers = _headers(client, user)

    no_password = client.patch("/api/v1/users/me", headers=headers, json={"phone": "13900001111"})
    assert no_password.status_code == 400
    assert "当前密码" in no_password.json()["message"]

    wrong_password = client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={"phone": "13900001111", "password": "WrongPass1"},
    )
    assert wrong_password.status_code == 400

    # 已被其他账号绑定
    with session_factory() as session:
        other_plain = decrypt_phone(session.get(User, other.id).phone)
    duplicated = client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={"phone": other_plain, "password": user.password},
    )
    assert duplicated.status_code == 409
    assert duplicated.json()["code"] == 40902

    ok = client.patch(
        "/api/v1/users/me",
        headers=headers,
        json={"phone": "13900001111", "password": user.password},
    )
    assert ok.status_code == 200
    assert ok.json()["data"]["phone_masked"] == "****1111"

    with session_factory() as session:
        stored = session.get(User, user.id)
        assert decrypt_phone(stored.phone) == "13900001111"


def test_change_phone_rejects_bad_format(
    client: TestClient, user_factory: Callable[..., SeededUser]
) -> None:
    user = user_factory()
    resp = client.patch(
        "/api/v1/users/me",
        headers=_headers(client, user),
        json={"phone": "12345", "password": user.password},
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == 42201


def test_dictionaries_are_public(
    client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    _add_campus(session_factory, "东校区")
    resp = client.get("/api/v1/meta/dictionaries")

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert [item["name"] for item in data["campuses"]] == ["东校区"]
    assert "categories" in data
