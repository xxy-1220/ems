from collections.abc import Callable
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.timeutil import utcnow
from app.models.item import Item, ItemStatus, ItemType
from app.models.notification import Notification
from app.models.reference import Campus, Category
from tests.conftest import SeededUser


def _login(client: TestClient, user: SeededUser) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"student_no": user.student_no, "password": user.password})
    assert resp.json()["code"] == 0, resp.json()
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _data(resp) -> dict:
    body = resp.json()
    assert body["code"] == 0, body
    return body["data"]


def _refs(session_factory: sessionmaker[Session]) -> dict[str, int]:
    with session_factory() as session:
        campus = Campus(name="主校区", sort_order=1)
        lost = Category(name="证件卡类", scope="lost", sort_order=1)
        session.add_all([campus, lost])
        session.commit()
        return {"campus": campus.id, "cat_lost": lost.id}


def _mk_lost(session_factory: sessionmaker[Session], refs: dict[str, int], publisher_id: int) -> int:
    with session_factory() as session:
        item = Item(
            item_no="LF2026121700001",
            type=ItemType.LOST,
            title="丢失校园卡一张",
            category_id=refs["cat_lost"],
            campus_id=refs["campus"],
            location_text="第三教学楼",
            happened_at=utcnow() - timedelta(days=1),
            description="蓝色卡套的校园卡，丢失于第三教学楼，请帮忙留意。",
            status=ItemStatus.PUBLISHED,
            publisher_id=publisher_id,
            view_count=0,
            expire_at=utcnow() + timedelta(days=20),
            published_at=utcnow(),
        )
        session.add(item)
        session.commit()
        return item.id


def test_claim_creates_notification_and_read_state(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
) -> None:
    refs = _refs(session_factory)
    owner = user_factory()
    applicant = user_factory()
    item_id = _mk_lost(session_factory, refs, owner.id)

    _data(
        client.post(
            f"/api/v1/items/{item_id}/claims",
            headers=_login(client, applicant),
            json={
                "description": "这是我丢失的校园卡，卡套为蓝色，卡号尾号 1234，可提供学生证核对。",
                "features": "蓝色卡套，卡面有轻微折痕",
            },
        )
    )

    owner_headers = _login(client, owner)
    listing = _data(client.get("/api/v1/notifications", headers=owner_headers))
    assert listing["unread"] == 1
    assert listing["total"] == 1
    notification = listing["items"][0]
    assert notification["event"] == "claim_received"
    assert notification["type"] == "BUSINESS"
    assert notification["link"] == "/my/claims"
    assert notification["read"] is False

    marked = _data(
        client.post("/api/v1/notifications/read", headers=owner_headers, json={"ids": [notification["id"]]})
    )
    assert marked["unread"] == 0

    # 全部已读对无未读用户是幂等的
    assert _data(client.post("/api/v1/notifications/read-all", headers=owner_headers))["unread"] == 0


def test_notifications_are_isolated_and_filterable(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
) -> None:
    first = user_factory()
    second = user_factory()
    with session_factory() as session:
        session.add_all(
            [
                Notification(user_id=first.id, event="system_a", title="系统消息", type="SYSTEM"),
                Notification(user_id=first.id, event="biz_a", title="业务消息", type="BUSINESS"),
                Notification(user_id=second.id, event="system_b", title="他人消息", type="SYSTEM"),
            ]
        )
        session.commit()

    headers = _login(client, first)
    all_rows = _data(client.get("/api/v1/notifications", headers=headers))
    assert all_rows["total"] == 2

    system_rows = _data(client.get("/api/v1/notifications", headers=headers, params={"type": "SYSTEM"}))
    assert system_rows["total"] == 1
    assert system_rows["items"][0]["title"] == "系统消息"

    # 标记他人通知无效，且不报错
    with session_factory() as session:
        other_id = session.scalars(select(Notification.id).where(Notification.user_id == second.id)).one()
    result = _data(
        client.post("/api/v1/notifications/read", headers=headers, json={"ids": [other_id]})
    )
    assert result["unread"] == 2

    assert client.get("/api/v1/notifications").json()["code"] == 40101


def test_notification_deduplicates_same_event(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
) -> None:
    user = user_factory()
    with session_factory() as session:
        from app.services import notification as notification_service

        notification_service.push(session, user.id, "same_event", "第一次", ref_type="item", ref_id=1)
        notification_service.push(session, user.id, "same_event", "第二次", ref_type="item", ref_id=1)
        session.commit()
        total = session.query(Notification).filter(Notification.user_id == user.id).count()
    assert total == 1
