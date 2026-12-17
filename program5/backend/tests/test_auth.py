from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.models.user import User, UserStatus
from tests.conftest import SeededUser


def _login(client: TestClient, student_no: str, password: str):
    return client.post("/api/v1/auth/login", json={"student_no": student_no, "password": password})


def test_login_success_returns_tokens_and_masked_phone(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
) -> None:
    user = user_factory()
    resp = _login(client, user.student_no, user.password)

    assert resp.status_code == 200
    body = resp.json()
    data = body["data"]
    assert body["code"] == 0
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["must_change_pwd"] is False
    assert data["user"]["student_no"] == user.student_no
    assert data["user"]["phone_masked"].startswith("****")
    assert "1380000" not in str(data)

    with session_factory() as session:
        assert session.get(User, user.id).last_login_at is not None


def test_wrong_password_and_unknown_account_share_same_message(
    client: TestClient, user_factory: Callable[..., SeededUser]
) -> None:
    user = user_factory()
    wrong = _login(client, user.student_no, "WrongPass1")
    unknown = _login(client, "20999999", "WrongPass1")

    assert wrong.status_code == 401
    assert wrong.json()["code"] == 40101
    assert unknown.json()["code"] == 40101
    assert wrong.json()["message"] == unknown.json()["message"]


def test_five_failures_lock_account(client: TestClient, user_factory: Callable[..., SeededUser]) -> None:
    user = user_factory()
    for _ in range(5):
        assert _login(client, user.student_no, "WrongPass1").status_code == 401

    locked = _login(client, user.student_no, user.password)
    assert locked.status_code == 429
    assert locked.json()["code"] == 42901


def test_first_login_requires_password_change(
    client: TestClient, user_factory: Callable[..., SeededUser]
) -> None:
    user = user_factory(must_change_pwd=True)
    resp = _login(client, user.student_no, user.password)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["must_change_pwd"] is True

    authorized = {"Authorization": f"Bearer {data['access_token']}"}
    blocked = client.get("/api/v1/_probe/protected", headers=authorized)
    assert blocked.status_code == 403
    assert blocked.json()["code"] == 40301


def test_banned_user_can_login_but_not_write(
    client: TestClient, user_factory: Callable[..., SeededUser]
) -> None:
    user = user_factory(status=UserStatus.BANNED)
    resp = _login(client, user.student_no, user.password)
    assert resp.status_code == 200

    headers = {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}
    assert client.get("/api/v1/_probe/protected", headers=headers).status_code == 200

    blocked = client.get("/api/v1/_probe/write", headers=headers)
    assert blocked.status_code == 403
    assert blocked.json()["code"] == 40302


def test_login_requires_token_for_protected_route(client: TestClient) -> None:
    resp = client.get("/api/v1/_probe/protected")
    assert resp.status_code == 401
    assert resp.json()["code"] == 40101


def test_login_rejects_malformed_student_no(client: TestClient) -> None:
    resp = client.post("/api/v1/auth/login", json={"student_no": "20", "password": "Passw0rd1"})
    assert resp.status_code == 422
    assert resp.json()["code"] == 42201


def test_change_password_flow(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
) -> None:
    user = user_factory(must_change_pwd=True)
    login = _login(client, user.student_no, user.password).json()["data"]
    headers = {"Authorization": f"Bearer {login['access_token']}"}

    changed = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"old_password": user.password, "new_password": "NewPass2026"},
    )
    assert changed.status_code == 200
    assert changed.json()["data"]["must_change_pwd"] is False

    with session_factory() as session:
        refreshed = session.get(User, user.id)
        assert refreshed is not None
        assert refreshed.must_change_pwd is False

    # 改密后旧令牌失效
    stale = client.get("/api/v1/_probe/protected", headers=headers)
    assert stale.status_code == 401
    assert stale.json()["code"] == 40102

    # 新密码可登录
    assert _login(client, user.student_no, "NewPass2026").status_code == 200


def test_change_password_rejects_wrong_old_password(
    client: TestClient, user_factory: Callable[..., SeededUser]
) -> None:
    user = user_factory()
    login = _login(client, user.student_no, user.password).json()["data"]
    resp = client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {login['access_token']}"},
        json={"old_password": "WrongOld1", "new_password": "NewPass2026"},
    )
    assert resp.status_code == 401
    assert resp.json()["code"] == 40101


def test_change_password_rejects_weak_password(
    client: TestClient, user_factory: Callable[..., SeededUser]
) -> None:
    user = user_factory()
    login = _login(client, user.student_no, user.password).json()["data"]
    headers = {"Authorization": f"Bearer {login['access_token']}"}

    too_short = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"old_password": user.password, "new_password": "Ab12"},
    )
    assert too_short.status_code == 422

    digits_only = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"old_password": user.password, "new_password": "123456789"},
    )
    assert digits_only.status_code == 400
    assert digits_only.json()["code"] == 40001

    same_as_old = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={"old_password": user.password, "new_password": user.password},
    )
    assert same_as_old.status_code == 400
    assert same_as_old.json()["code"] == 40001


def test_refresh_issues_new_access_token(
    client: TestClient, user_factory: Callable[..., SeededUser]
) -> None:
    user = user_factory()
    login = _login(client, user.student_no, user.password).json()["data"]

    resp = client.post("/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]})
    assert resp.status_code == 200
    access = resp.json()["data"]["access_token"]

    ok = client.get("/api/v1/_probe/protected", headers={"Authorization": f"Bearer {access}"})
    assert ok.status_code == 200


def test_refresh_rejects_access_token(client: TestClient, user_factory: Callable[..., SeededUser]) -> None:
    user = user_factory()
    login = _login(client, user.student_no, user.password).json()["data"]

    resp = client.post("/api/v1/auth/refresh", json={"refresh_token": login["access_token"]})
    assert resp.status_code == 401
    assert resp.json()["code"] == 40101
