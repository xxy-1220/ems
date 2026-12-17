from collections.abc import Callable
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.timeutil import utcnow
from app.models.item import Item, ItemStatus, ItemType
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


def _mk_item(session_factory: sessionmaker[Session], publisher_id: int) -> int:
    with session_factory() as session:
        campus = Campus(name="主校区", sort_order=1)
        category = Category(name="数码电子", scope="trade", sort_order=1)
        session.add_all([campus, category])
        session.flush()
        item = Item(
            item_no="TR2026121700301",
            type=ItemType.SALE,
            title="二手显示器出售",
            category_id=category.id,
            campus_id=campus.id,
            location_text="宿舍楼下",
            happened_at=utcnow() - timedelta(days=1),
            price="500.00",
            negotiable=False,
            description="24 寸显示器，画面正常，接口齐全，支持当面验货。",
            status=ItemStatus.ON_SALE,
            publisher_id=publisher_id,
            view_count=0,
            expire_at=utcnow() + timedelta(days=30),
            published_at=utcnow(),
        )
        session.add(item)
        session.commit()
        return item.id


def test_toggle_favorite_and_list(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    item_id = _mk_item(session_factory, seller.id)
    headers = _login(client, buyer)

    added = _data(client.post(f"/api/v1/items/{item_id}/favorite", headers=headers))
    assert added["favorited"] is True
    assert added["favorite_count"] == 1

    detail = _data(client.get(f"/api/v1/items/{item_id}", headers=headers))
    assert detail["favorited"] is True

    listing = _data(client.get("/api/v1/favorites", headers=headers))
    assert listing["total"] == 1
    assert listing["items"][0]["id"] == item_id

    removed = _data(client.post(f"/api/v1/items/{item_id}/favorite", headers=headers))
    assert removed["favorited"] is False
    assert _data(client.get("/api/v1/favorites", headers=headers))["total"] == 0


def test_favorite_requires_visible_item(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
) -> None:
    user = user_factory()
    with session_factory() as session:
        campus = Campus(name="西校区", sort_order=2)
        category = Category(name="其他", scope="both", sort_order=2)
        session.add_all([campus, category])
        session.flush()
        draft = Item(
            item_no="TR2026121700302",
            type=ItemType.SALE,
            title="草稿商品不可收藏",
            category_id=category.id,
            campus_id=campus.id,
            location_text="宿舍楼下",
            happened_at=utcnow() - timedelta(days=1),
            price="10.00",
            negotiable=False,
            description="这是一条草稿信息，用于校验收藏的状态限制逻辑。",
            status=ItemStatus.DRAFT,
            publisher_id=user.id,
            view_count=0,
            expire_at=utcnow() + timedelta(days=30),
        )
        session.add(draft)
        session.commit()
        item_id = draft.id

    resp = client.post(f"/api/v1/items/{item_id}/favorite", headers=_login(client, user))
    assert resp.json()["code"] == 40901
    assert client.get("/api/v1/favorites", headers=_login(client, user)).json()["code"] == 0
