from collections.abc import Callable
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.timeutil import utcnow
from app.models.audit import AuditLog
from app.models.dict import DictEntry
from app.models.item import Item, ItemStatus, ItemType
from app.models.reference import Campus, Category
from app.models.user import User, UserRole, UserStatus
from tests.conftest import SeededUser


def _login(client: TestClient, user: SeededUser, password: str | None = None) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"student_no": user.student_no, "password": password or user.password},
    )
    assert resp.json()["code"] == 0, resp.json()
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _data(resp) -> dict:
    body = resp.json()
    assert body["code"] == 0, body
    return body["data"]


def _refs(session_factory: sessionmaker[Session]) -> dict[str, int]:
    with session_factory() as session:
        campus = Campus(name="主校区", sort_order=1)
        trade = Category(name="数码电子", scope="trade", sort_order=1)
        session.add_all([campus, trade])
        session.commit()
        return {"campus": campus.id, "cat_trade": trade.id}


def _mk_pending(
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
    publisher_id: int,
    *,
    no: str = "TR2026121700401",
    description: str = "九成新机械键盘，功能正常，附原装包装盒，支持当面验货。",
) -> int:
    with session_factory() as session:
        item = Item(
            item_no=no,
            type=ItemType.SALE,
            title="九成新机械键盘",
            category_id=refs["cat_trade"],
            campus_id=refs["campus"],
            location_text="图书馆一楼",
            happened_at=utcnow() - timedelta(days=1),
            price="200.00",
            negotiable=True,
            description=description,
            status=ItemStatus.PENDING,
            publisher_id=publisher_id,
            view_count=0,
            expire_at=utcnow() + timedelta(days=30),
        )
        session.add(item)
        session.commit()
        return item.id


def test_pending_queue_and_review(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
) -> None:
    refs = _refs(session_factory)
    publisher = user_factory()
    admin = user_factory(role=UserRole.ADMIN)
    first_id = _mk_pending(session_factory, refs, publisher.id, no="TR2026121700401")
    second_id = _mk_pending(session_factory, refs, publisher.id, no="TR2026121700402")
    headers = _login(client, admin)

    pending = _data(client.get("/api/v1/admin/items/pending", headers=headers))
    assert pending["total"] == 2
    assert pending["stats"]["pending"] == 2
    assert pending["items"][0]["description"]

    missing_reason = client.post(
        f"/api/v1/admin/items/{first_id}/review",
        headers=headers,
        json={"action": "reject"},
    )
    assert missing_reason.json()["code"] == 42201

    rejected = _data(
        client.post(
            f"/api/v1/admin/items/{first_id}/review",
            headers=headers,
            json={"action": "reject", "reason_code": "FAKE", "note": "图片与描述不符"},
        )
    )
    assert rejected["status"] == "REJECTED"

    approved = _data(
        client.post(f"/api/v1/admin/items/{second_id}/review", headers=headers, json={"action": "approve"})
    )
    assert approved["status"] == "ON_SALE"

    with session_factory() as session:
        item = session.get(Item, second_id)
        assert item.published_at is not None
    assert _data(client.get("/api/v1/notifications", headers=_login(client, publisher)))["unread"] >= 2

    again = client.post(
        f"/api/v1/admin/items/{second_id}/review", headers=headers, json={"action": "approve"}
    )
    assert again.json()["code"] == 40901

    stats = _data(client.get("/api/v1/admin/items/pending", headers=headers))["stats"]
    assert stats["pending"] == 0
    assert stats["today_approved"] == 1
    assert stats["today_rejected"] == 1


def test_user_management(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
) -> None:
    admin = user_factory(role=UserRole.ADMIN)
    target = user_factory()
    headers = _login(client, admin)

    listing = _data(client.get("/api/v1/admin/users", headers=headers, params={"keyword": target.student_no}))
    assert listing["total"] == 1
    card = listing["items"][0]
    assert "****" in card["student_no"]
    assert card["phone_masked"].startswith("***")

    self_ban = client.post(
        f"/api/v1/admin/users/{admin.id}/ban",
        headers=headers,
        json={"reason": "自测", "until": (utcnow() + timedelta(days=7)).isoformat()},
    )
    assert self_ban.json()["code"] == 40001

    banned = _data(
        client.post(
            f"/api/v1/admin/users/{target.id}/ban",
            headers=headers,
            json={"reason": "多次发布违禁物品", "until": (utcnow() + timedelta(days=30)).isoformat()},
        )
    )
    assert banned["status"] == "BANNED"
    assert banned["violation_count"] == 1

    duplicate_ban = client.post(
        f"/api/v1/admin/users/{target.id}/ban",
        headers=headers,
        json={"reason": "重复封禁", "until": (utcnow() + timedelta(days=7)).isoformat()},
    )
    assert duplicate_ban.json()["code"] == 40901

    # 封禁账号仍可登录查看，但不能发布
    target_headers = _login(client, target)
    publish = client.get("/api/v1/_probe/write", headers=target_headers)
    assert publish.json()["code"] == 40302

    unbanned = _data(
        client.post(f"/api/v1/admin/users/{target.id}/unban", headers=headers, json={"reason": "申诉通过"})
    )
    assert unbanned["status"] == "ACTIVE"

    reset = _data(client.post(f"/api/v1/admin/users/{target.id}/reset-password", headers=headers))
    relogin = client.post(
        "/api/v1/auth/login",
        json={"student_no": target.student_no, "password": reset["initial_password"]},
    )
    assert relogin.json()["code"] == 0
    assert relogin.json()["data"]["must_change_pwd"] is True

    # 审核员与普通用户不能访问用户管理
    auditor = user_factory(role=UserRole.AUDITOR)
    assert client.get("/api/v1/admin/users", headers=_login(client, auditor)).json()["code"] == 40301


def test_dict_management_and_sensitive_words(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
) -> None:
    admin = user_factory(role=UserRole.ADMIN)
    headers = _login(client, admin)

    created = _data(
        client.post(
            "/api/v1/admin/dict/categories",
            headers=headers,
            json={"name": "实验器材", "scope": "trade", "sort_order": 5},
        )
    )
    assert created["name"] == "实验器材"

    duplicate = client.post(
        "/api/v1/admin/dict/categories",
        headers=headers,
        json={"name": "实验器材"},
    )
    assert duplicate.json()["code"] == 40902

    # 被引用后只能停用
    with session_factory() as session:
        campus = Campus(name="南校区", sort_order=3)
        session.add(campus)
        session.flush()
        item = Item(
            item_no="TR2026121700403",
            type=ItemType.SALE,
            title="实验器材转让",
            category_id=created["id"],
            campus_id=campus.id,
            location_text="实验楼",
            happened_at=utcnow() - timedelta(days=1),
            price="50.00",
            negotiable=False,
            description="课程结束转让实验器材，功能完好，可当面验货。",
            status=ItemStatus.ON_SALE,
            publisher_id=admin.id,
            view_count=0,
            expire_at=utcnow() + timedelta(days=30),
        )
        session.add(item)
        session.commit()

    blocked = client.delete(f"/api/v1/admin/dict/categories/{created['id']}", headers=headers)
    assert blocked.json()["code"] == 42201

    disabled = _data(
        client.patch(
            f"/api/v1/admin/dict/categories/{created['id']}",
            headers=headers,
            json={"is_active": False},
        )
    )
    assert disabled["is_active"] is False

    word = _data(
        client.post(
            "/api/v1/admin/dict/sensitive",
            headers=headers,
            json={"name": "违禁词示例", "level": "HIGH"},
        )
    )
    assert word["level"] == "HIGH"

    from app.core.errors import BizError
    from app.services import dict as dict_service

    with session_factory() as session:
        assert session.scalar(
            select(DictEntry.id).where(DictEntry.dict_type == "SENSITIVE", DictEntry.name == "违禁词示例")
        )
        try:
            dict_service.enforce_text(session, "这段描述包含违禁词示例，应被拦截")
        except BizError as exc:
            assert exc.code == 42201
        else:
            raise AssertionError("高危敏感词未被拦截")


def test_audit_logs_and_stats_export(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
) -> None:
    admin = user_factory(role=UserRole.ADMIN)
    publisher = user_factory()
    headers = _login(client, admin)

    refs = _refs(session_factory)
    item_id = _mk_pending(session_factory, refs, publisher.id)
    _data(client.post(f"/api/v1/admin/items/{item_id}/review", headers=headers, json={"action": "approve"}))

    logs = _data(client.get("/api/v1/admin/audit-logs", headers=headers))
    assert logs["total"] >= 1
    assert any(row["action"].startswith("item.") for row in logs["items"])

    overview = _data(client.get("/api/v1/admin/stats/overview", headers=headers))
    assert overview["cards"]["publish_count"] >= 1
    assert len(overview["trend"]) == 30
    assert overview["campus_compare"]

    export = client.get("/api/v1/admin/stats/export", headers=headers, params={"type": "items"})
    assert export.status_code == 200
    assert "text/csv" in export.headers["content-type"]
    assert "业务号" in export.text

    with session_factory() as session:
        actions = [row.action for row in session.scalars(select(AuditLog)).all()]
        assert "stats.export" in actions

    # 审核员无导出权限
    auditor = user_factory(role=UserRole.AUDITOR)
    assert (
        client.get("/api/v1/admin/stats/export", headers=_login(client, auditor), params={"type": "items"}).json()[
            "code"
        ]
        == 40301
    )
