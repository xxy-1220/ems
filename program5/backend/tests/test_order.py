from collections.abc import Callable
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update as sa_update
from sqlalchemy.orm import Session, sessionmaker

from app.core.timeutil import utcnow
from app.models.bid import BidStatus, TradeBid
from app.models.item import Item, ItemStatus, ItemType
from app.models.order import OrderStatus, TradeOrder
from app.models.reference import Campus, Category
from app.models.user import User, UserStatus
from app.services import order as order_service
from tests.conftest import SeededUser


_LOGIN_CACHE: dict[tuple[int, str], dict[str, str]] = {}


@pytest.fixture(autouse=True)
def _reset_login_cache() -> None:
    """同一测试内复用令牌，避免触发登录限流（5 次/分钟）。"""
    _LOGIN_CACHE.clear()


def _login(client: TestClient, user: SeededUser) -> dict[str, str]:
    key = (id(client), user.student_no)
    if key not in _LOGIN_CACHE:
        resp = client.post("/api/v1/auth/login", json={"student_no": user.student_no, "password": user.password})
        _LOGIN_CACHE[key] = {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}
    return _LOGIN_CACHE[key]


@pytest.fixture()
def refs(session_factory: sessionmaker[Session]) -> dict[str, int]:
    with session_factory() as session:
        campus = Campus(name="主校区", sort_order=1)
        trade = Category(name="数码电子", scope="trade", sort_order=1)
        session.add_all([campus, trade])
        session.commit()
        return {"campus": campus.id, "cat_trade": trade.id}


def _mk_sale(
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
    publisher_id: int,
    *,
    item_no: str = "TR2026121700001",
    price: str = "100.00",
) -> int:
    with session_factory() as session:
        item = Item(
            item_no=item_no,
            type=ItemType.SALE,
            title="九成新机械键盘出售",
            category_id=refs["cat_trade"],
            campus_id=refs["campus"],
            location_text="图书馆一楼大厅",
            happened_at=utcnow() - timedelta(days=1),
            price=price,
            negotiable=False,
            description="自用机械键盘，手感良好，无拆修，支持当面验货。",
            status=ItemStatus.ON_SALE,
            publisher_id=publisher_id,
            view_count=0,
            expire_at=utcnow() + timedelta(days=6),
            published_at=utcnow(),
        )
        session.add(item)
        session.commit()
        return item.id


def _bid(client: TestClient, headers: dict[str, str], item_id: int, price: str):
    return client.post(
        f"/api/v1/items/{item_id}/bids",
        headers=headers,
        json={
            "bid_price": price,
            "message": "诚意购买，今天下午可以面交",
            "trade_place": "图书馆一楼大厅",
            "trade_at": (utcnow() + timedelta(days=1)).isoformat(),
        },
    )


def _data(resp) -> dict:
    body = resp.json()
    assert body["code"] == 0, body
    return body["data"]


def _place_order(
    client: TestClient,
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
    seller: SeededUser,
    buyer: SeededUser,
    *,
    price: str = "150.00",
    item_no: str = "TR2026121700001",
) -> dict[str, int]:
    """建商品 → 买家出价 → 卖家确认成交，返回 item/bid/order 编号。"""
    item_id = _mk_sale(session_factory, refs, seller.id, item_no=item_no)
    bid = _data(_bid(client, _login(client, buyer), item_id, price))
    accepted = _data(
        client.post(f"/api/v1/bids/{bid['bid']['id']}/accept", headers=_login(client, seller), json={})
    )
    return {"item_id": item_id, "bid_id": bid["bid"]["id"], "order_id": accepted["order_id"]}


def test_confirm_flow_completes_order(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    ids = _place_order(client, session_factory, refs, seller, buyer)
    buyer_headers = _login(client, buyer)
    seller_headers = _login(client, seller)

    first = _data(
        client.post(
            f"/api/v1/orders/{ids['order_id']}/confirm", headers=buyer_headers, json={"action": "RECEIVE"}
        )
    )
    assert first["status"] == "RESERVED"
    assert first["settle_mode"] is None
    assert first["item_status"] == "RESERVED"

    second = _data(
        client.post(
            f"/api/v1/orders/{ids['order_id']}/confirm", headers=seller_headers, json={"action": "DELIVER"}
        )
    )
    assert second["status"] == "COMPLETED"
    assert second["settle_mode"] == "BOTH"
    assert second["item_status"] == "SOLD"

    with session_factory() as session:
        order = session.get(TradeOrder, ids["order_id"])
        assert order is not None and order.status == OrderStatus.COMPLETED
        assert str(order.deal_price) == "150.00"
        item = session.get(Item, ids["item_id"])
        assert item is not None and item.status == ItemStatus.SOLD

    detail = _data(client.get(f"/api/v1/orders/{ids['order_id']}", headers=buyer_headers))
    assert detail["counterpart"]["nickname"] == _nickname(session_factory, seller.id)
    assert detail["counterpart"]["phone"]
    assert detail["capabilities"] == []


def _nickname(session_factory: sessionmaker[Session], user_id: int) -> str:
    with session_factory() as session:
        user = session.get(User, user_id)
        assert user is not None
        return user.nickname


def test_only_parties_can_view_or_confirm(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    outsider = user_factory()
    ids = _place_order(client, session_factory, refs, seller, buyer)
    headers = _login(client, outsider)

    view = client.get(f"/api/v1/orders/{ids['order_id']}", headers=headers)
    assert view.status_code == 403
    assert view.json()["code"] == 40301

    confirm = client.post(
        f"/api/v1/orders/{ids['order_id']}/confirm", headers=headers, json={"action": "RECEIVE"}
    )
    assert confirm.json()["code"] == 40301

    cancel = client.post(f"/api/v1/orders/{ids['order_id']}/cancel", headers=headers, json={})
    assert cancel.json()["code"] == 40301


def test_confirm_requires_correct_role(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    ids = _place_order(client, session_factory, refs, seller, buyer)

    resp = client.post(
        f"/api/v1/orders/{ids['order_id']}/confirm", headers=_login(client, buyer), json={"action": "DELIVER"}
    )
    assert resp.json()["code"] == 40301


def test_duplicate_confirm_conflicts(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    ids = _place_order(client, session_factory, refs, seller, buyer)
    headers = _login(client, buyer)

    _data(client.post(f"/api/v1/orders/{ids['order_id']}/confirm", headers=headers, json={"action": "RECEIVE"}))
    again = client.post(f"/api/v1/orders/{ids['order_id']}/confirm", headers=headers, json={"action": "RECEIVE"})

    assert again.status_code == 409
    assert again.json()["code"] == 40901


def test_cancel_by_buyer_falls_back_to_next_bid(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    high = user_factory()
    mid = user_factory()
    low = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id)
    _data(_bid(client, _login(client, low), item_id, "120.00"))
    _data(_bid(client, _login(client, mid), item_id, "130.00"))
    first = _data(_bid(client, _login(client, high), item_id, "150.00"))
    order = _data(
        client.post(f"/api/v1/bids/{first['bid']['id']}/accept", headers=_login(client, seller), json={})
    )

    result = _data(
        client.post(f"/api/v1/orders/{order['order_id']}/cancel", headers=_login(client, high), json={})
    )

    assert result["status"] == "CANCELED"
    assert result["item_status"] == "RESERVED"
    assert result["violation_count"] == 1
    assert result["next_order_no"].startswith("OD")
    with session_factory() as session:
        statuses = {
            str(bid.bid_price): bid.status for bid in session.scalars(select(TradeBid)).all()
        }
        assert statuses["150.00"] == BidStatus.CANCELED
        assert statuses["130.00"] == BidStatus.ACCEPTED
        assert statuses["120.00"] == BidStatus.REJECTED
        next_order = session.get(TradeOrder, result["next_order_id"])
        assert next_order is not None
        assert next_order.extend_count == 1
        assert str(next_order.deal_price) == "130.00"
        assert next_order.buyer_id == mid.id
        buyer = session.get(User, high.id)
        assert buyer is not None and buyer.violation_count == 1


def test_cancel_by_seller_requires_reason(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    ids = _place_order(client, session_factory, refs, seller, buyer)
    headers = _login(client, seller)

    missing = client.post(f"/api/v1/orders/{ids['order_id']}/cancel", headers=headers, json={})
    assert missing.json()["code"] == 40001

    ok = _data(
        client.post(
            f"/api/v1/orders/{ids['order_id']}/cancel", headers=headers, json={"reason": "商品已损坏"}
        )
    )
    assert ok["status"] == "CANCELED"
    assert ok["item_status"] == "ON_SALE"
    assert ok["next_order_id"] is None
    with session_factory() as session:
        user = session.get(User, seller.id)
        assert user is not None and user.violation_count == 1
        order = session.get(TradeOrder, ids["order_id"])
        assert order is not None and order.cancel_reason == "商品已损坏"


def test_cancel_after_confirm_requires_admin(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    ids = _place_order(client, session_factory, refs, seller, buyer)
    headers = _login(client, buyer)
    _data(client.post(f"/api/v1/orders/{ids['order_id']}/confirm", headers=headers, json={"action": "RECEIVE"}))

    resp = client.post(f"/api/v1/orders/{ids['order_id']}/cancel", headers=headers, json={})

    assert resp.json()["code"] == 40901
    assert "管理员" in resp.json()["message"]


def test_fallback_limit_returns_item_to_on_sale(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyers = [user_factory() for _ in range(4)]
    item_id = _mk_sale(session_factory, refs, seller.id)
    for index, buyer in enumerate(buyers):
        _data(_bid(client, _login(client, buyer), item_id, f"{150 - index * 10}.00"))
    seller_headers = _login(client, seller)
    top_bid = _data(client.get(f"/api/v1/items/{item_id}/bids", headers=seller_headers))["items"][0]
    first = _data(client.post(f"/api/v1/bids/{top_bid['id']}/accept", headers=seller_headers, json={}))

    order_id = first["order_id"]
    results = []
    for index in range(4):
        actor = _login(client, buyers[index])
        result = _data(client.post(f"/api/v1/orders/{order_id}/cancel", headers=actor, json={}))
        results.append(result)
        if result["next_order_id"] is None:
            break
        order_id = result["next_order_id"]

    assert [item["next_order_id"] is None for item in results] == [False, False, False, True]
    assert results[-1]["item_status"] == "ON_SALE"
    with session_factory() as session:
        item = session.get(Item, item_id)
        assert item is not None and item.status == ItemStatus.ON_SALE
        active = session.scalar(
            select(func.count(TradeOrder.id)).where(
                TradeOrder.item_id == item_id, TradeOrder.status == OrderStatus.RESERVED
            )
        )
        assert active == 0


def test_my_orders_role_and_status_filter(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    other = user_factory()
    ids = _place_order(client, session_factory, refs, seller, buyer)

    buyer_cards = _data(client.get("/api/v1/orders/mine?role=buyer", headers=_login(client, buyer)))
    assert buyer_cards["total"] == 1
    assert buyer_cards["items"][0]["role"] == "buyer"
    assert buyer_cards["items"][0]["order_no"].startswith("OD")
    assert buyer_cards["items"][0]["item"]["id"] == ids["item_id"]
    assert buyer_cards["items"][0]["capabilities"] == ["receive", "cancel"]

    seller_cards = _data(client.get("/api/v1/orders/mine?role=seller", headers=_login(client, seller)))
    assert seller_cards["total"] == 1
    assert seller_cards["items"][0]["role"] == "seller"
    assert seller_cards["items"][0]["capabilities"] == ["deliver", "cancel"]

    assert _data(client.get("/api/v1/orders/mine", headers=_login(client, other)))["total"] == 0
    assert _data(client.get("/api/v1/orders/mine?status=CANCELED", headers=_login(client, buyer)))["total"] == 0
    bad = client.get("/api/v1/orders/mine?role=watcher", headers=_login(client, buyer))
    assert bad.json()["code"] == 40001


def test_release_expired_reservation_task(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    ids = _place_order(client, session_factory, refs, seller, buyer)
    with session_factory() as session:
        session.execute(
            sa_update(TradeOrder)
            .where(TradeOrder.id == ids["order_id"])
            .values(created_at=utcnow() - timedelta(hours=25))
        )
        session.commit()
        handled = order_service.release_expired_reservations(session)

    assert handled == 1
    with session_factory() as session:
        order = session.get(TradeOrder, ids["order_id"])
        assert order is not None and order.status == OrderStatus.CANCELED
        assert order.canceled_by is None
        item = session.get(Item, ids["item_id"])
        assert item is not None and item.status == ItemStatus.ON_SALE


def test_auto_confirm_bids_task(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id)
    _data(_bid(client, _login(client, buyer), item_id, "150.00"))
    with session_factory() as session:
        session.execute(
            sa_update(TradeBid)
            .where(TradeBid.item_id == item_id)
            .values(created_at=utcnow() - timedelta(hours=49))
        )
        session.commit()
        handled = order_service.auto_confirm_bids(session)

    assert handled == 1
    with session_factory() as session:
        item = session.get(Item, item_id)
        assert item is not None and item.status == ItemStatus.RESERVED
        order = session.scalar(select(TradeOrder).where(TradeOrder.item_id == item_id))
        assert order is not None and order.status == OrderStatus.RESERVED
        assert order.buyer_id == buyer.id
        bid = session.scalar(select(TradeBid).where(TradeBid.item_id == item_id))
        assert bid is not None and bid.status == BidStatus.ACCEPTED


def test_single_confirm_settles_after_48h(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    ids = _place_order(client, session_factory, refs, seller, buyer)
    _data(
        client.post(
            f"/api/v1/orders/{ids['order_id']}/confirm",
            headers=_login(client, buyer),
            json={"action": "RECEIVE"},
        )
    )
    with session_factory() as session:
        session.execute(
            sa_update(TradeOrder)
            .where(TradeOrder.id == ids["order_id"])
            .values(buyer_confirmed_at=utcnow() - timedelta(hours=49))
        )
        session.commit()
        handled = order_service.settle_single_confirm(session)

    assert handled == 1
    with session_factory() as session:
        order = session.get(TradeOrder, ids["order_id"])
        assert order is not None and order.status == OrderStatus.COMPLETED
        assert order.settle_mode is not None and order.settle_mode.value == "SINGLE"
        item = session.get(Item, ids["item_id"])
        assert item is not None and item.status == ItemStatus.SOLD


def test_violation_limit_blocks_bidding(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    ids = _place_order(client, session_factory, refs, seller, buyer)
    with session_factory() as session:
        session.execute(sa_update(User).where(User.id == buyer.id).values(violation_count=2))
        session.commit()

    _data(client.post(f"/api/v1/orders/{ids['order_id']}/cancel", headers=_login(client, buyer), json={}))

    with session_factory() as session:
        user = session.get(User, buyer.id)
        assert user is not None
        assert user.violation_count == 3
        assert user.status == UserStatus.LIMITED
        assert user.limited_until is not None

    other_item = _mk_sale(session_factory, refs, seller.id, item_no="TR2026121700002")
    resp = _bid(client, _login(client, buyer), other_item, "120.00")
    assert resp.json()["code"] == 40302
