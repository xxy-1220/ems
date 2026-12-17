from collections.abc import Callable
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.timeutil import utcnow
from app.models.item import Item, ItemStatus, ItemType
from app.models.order import OrderStatus, TradeOrder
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


def _mk_completed_order(
    session_factory: sessionmaker[Session],
    seller_id: int,
    buyer_id: int,
    *,
    no: str,
    completed_days_ago: int = 0,
    status: OrderStatus = OrderStatus.COMPLETED,
) -> int:
    with session_factory() as session:
        campus = Campus(name=f"校区{no}", sort_order=1)
        category = Category(name=f"分类{no}", scope="trade", sort_order=1)
        session.add_all([campus, category])
        session.flush()
        item = Item(
            item_no=f"TR{no}",
            type=ItemType.SALE,
            title="二手显示器出售",
            category_id=category.id,
            campus_id=campus.id,
            location_text="宿舍楼下",
            happened_at=utcnow() - timedelta(days=2),
            price="500.00",
            negotiable=False,
            description="24 寸显示器，画面正常，接口齐全，支持当面验货。",
            status=ItemStatus.SOLD if status == OrderStatus.COMPLETED else ItemStatus.RESERVED,
            publisher_id=seller_id,
            view_count=0,
            expire_at=utcnow() + timedelta(days=30),
            published_at=utcnow() - timedelta(days=2),
        )
        session.add(item)
        session.flush()
        completed_at = utcnow() - timedelta(days=completed_days_ago) if status == OrderStatus.COMPLETED else None
        order = TradeOrder(
            order_no=f"OD{no}",
            item_id=item.id,
            bid_id=1,
            buyer_id=buyer_id,
            seller_id=seller_id,
            listed_price="500.00",
            deal_price="480.00",
            trade_place="宿舍楼下",
            trade_at=utcnow() - timedelta(days=1),
            status=status,
            completed_at=completed_at,
        )
        session.add(order)
        session.commit()
        return order.id


def test_both_sides_can_review_once(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    order_id = _mk_completed_order(session_factory, seller.id, buyer.id, no="2026121700201")

    buyer_headers = _login(client, buyer)
    created = _data(
        client.post(
            f"/api/v1/orders/{order_id}/review",
            headers=buyer_headers,
            json={"score": 5, "content": "卖家很爽快，实物与描述一致"},
        )
    )
    assert created["ok"] is True
    assert created["review"]["score"] == 5

    duplicate = client.post(
        f"/api/v1/orders/{order_id}/review",
        headers=buyer_headers,
        json={"score": 4, "content": "重复提交的评价内容"},
    )
    assert duplicate.json()["code"] == 40902

    seller_review = _data(
        client.post(
            f"/api/v1/orders/{order_id}/review",
            headers=_login(client, seller),
            json={"score": 5},
        )
    )
    assert seller_review["review"]["score"] == 5

    # 对方收到评价通知
    assert _data(client.get("/api/v1/notifications", headers=_login(client, seller)))["unread"] >= 1


def test_review_rules(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    outsider = user_factory()

    reserved_id = _mk_completed_order(
        session_factory, seller.id, buyer.id, no="2026121700202", status=OrderStatus.RESERVED
    )
    not_completed = client.post(
        f"/api/v1/orders/{reserved_id}/review",
        headers=_login(client, buyer),
        json={"score": 5},
    )
    assert not_completed.json()["code"] == 40901

    expired_id = _mk_completed_order(
        session_factory, seller.id, buyer.id, no="2026121700203", completed_days_ago=8
    )
    out_of_window = client.post(
        f"/api/v1/orders/{expired_id}/review",
        headers=_login(client, buyer),
        json={"score": 5},
    )
    assert out_of_window.json()["code"] == 42201

    fresh_id = _mk_completed_order(session_factory, seller.id, buyer.id, no="2026121700204")
    outsider_resp = client.post(
        f"/api/v1/orders/{fresh_id}/review",
        headers=_login(client, outsider),
        json={"score": 5},
    )
    assert outsider_resp.json()["code"] == 40301

    bad_score = client.post(
        f"/api/v1/orders/{fresh_id}/review",
        headers=_login(client, buyer),
        json={"score": 0},
    )
    assert bad_score.json()["code"] == 40001
