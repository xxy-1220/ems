from collections.abc import Callable
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.timeutil import utcnow
from app.models.bid import BidStatus, TradeBid, TradeBidLog
from app.models.item import Item, ItemStatus, ItemStatusLog, ItemType
from app.models.order import OrderStatus, TradeOrder
from app.models.reference import Campus, Category
from tests.conftest import SeededUser


def _login(client: TestClient, user: SeededUser) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"student_no": user.student_no, "password": user.password})
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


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
    status: ItemStatus = ItemStatus.ON_SALE,
    price: str = "100.00",
    negotiable: bool = False,
    item_no: str = "TR2026121700001",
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
            item_condition=None,
            negotiable=negotiable,
            description="自用机械键盘，手感良好，无拆修，支持当面验货。",
            status=status,
            publisher_id=publisher_id,
            view_count=0,
            expire_at=utcnow() + timedelta(days=6),
            published_at=utcnow(),
        )
        session.add(item)
        session.commit()
        return item.id


def _bid_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "bid_price": "120.00",
        "message": "诚意购买，今天下午可以面交",
        "trade_place": "图书馆一楼大厅",
        "trade_at": (utcnow() + timedelta(days=1)).isoformat(),
    }
    payload.update(overrides)
    return payload


def _bid(client: TestClient, headers: dict[str, str], item_id: int, **overrides: object):
    return client.post(f"/api/v1/items/{item_id}/bids", headers=headers, json=_bid_payload(**overrides))


def _data(resp) -> dict:
    body = resp.json()
    assert body["code"] == 0, body
    return body["data"]


def test_submit_bid_marks_highest_and_updates_summary(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id)

    data = _data(_bid(client, _login(client, buyer), item_id, bid_price="100.00"))

    assert data["bid"]["status"] == "ACTIVE"
    assert data["bid"]["is_highest"] is True
    assert data["bid"]["bid_price"] == "100.00"
    assert data["bid_summary"] == {"bid_count": 1, "highest_price": "100.00"}

    detail = _data(client.get(f"/api/v1/items/{item_id}", headers=_login(client, buyer)))
    assert detail["bid_summary"]["bid_count"] == 1
    assert detail["my_bid"]["is_highest"] is True


def test_bid_below_list_price_rejected_when_not_negotiable(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id, price="100.00")

    resp = _bid(client, _login(client, buyer), item_id, bid_price="90.00")

    assert resp.status_code == 400
    assert resp.json()["code"] == 40001
    assert "不得低于标价" in resp.json()["message"]


def test_negotiable_item_allows_lower_bid(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id, price="100.00", negotiable=True)

    data = _data(_bid(client, _login(client, buyer), item_id, bid_price="80.00"))

    assert data["bid"]["bid_price"] == "80.00"


def test_owner_cannot_bid_own_item(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id)

    resp = _bid(client, _login(client, seller), item_id)

    assert resp.json()["code"] == 40001
    assert "不能对自己发布的商品出价" in resp.json()["message"]


def test_bid_requires_on_sale_status(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id, status=ItemStatus.RESERVED)

    resp = _bid(client, _login(client, buyer), item_id)

    assert resp.status_code == 409
    assert resp.json()["code"] == 40901


def test_repeat_bid_updates_single_row_and_keeps_history(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id)

    first = _data(_bid(client, _login(client, buyer), item_id, bid_price="100.00"))
    second = _data(_bid(client, _login(client, buyer), item_id, bid_price="150.00"))

    assert first["bid"]["id"] == second["bid"]["id"]
    assert second["bid"]["bid_price"] == "150.00"
    assert second["bid_summary"]["bid_count"] == 1
    with session_factory() as session:
        assert session.scalar(select(func.count(TradeBid.id))) == 1
        prices = session.scalars(select(TradeBidLog.bid_price).order_by(TradeBidLog.id)).all()
        assert [str(price) for price in prices] == ["100.00", "150.00"]


def test_highest_flag_moves_to_higher_bid(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    low = user_factory()
    high = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id)

    _data(_bid(client, _login(client, low), item_id, bid_price="110.00"))
    _data(_bid(client, _login(client, high), item_id, bid_price="130.00"))

    with session_factory() as session:
        flags = {
            bid.buyer_id: bid.is_highest
            for bid in session.scalars(select(TradeBid).where(TradeBid.item_id == item_id)).all()
        }
    assert flags == {low.id: False, high.id: True}


def test_bid_list_sorted_and_hides_message_from_others(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    first = user_factory()
    second = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id)

    _data(_bid(client, _login(client, first), item_id, bid_price="100.00"))
    _data(_bid(client, _login(client, second), item_id, bid_price="140.00"))

    public = _data(client.get(f"/api/v1/items/{item_id}/bids"))
    assert [card["bid_price"] for card in public["items"]] == ["140.00", "100.00"]
    assert public["highest_price"] == "140.00"
    assert public["bid_count"] == 2
    assert all(card["message"] is None for card in public["items"])
    assert all(card["trade_place"] is None for card in public["items"])
    assert all(card["buyer"]["nickname"].endswith("**") for card in public["items"])
    assert all(card["capabilities"] == [] for card in public["items"])

    seller_view = _data(client.get(f"/api/v1/items/{item_id}/bids", headers=_login(client, seller)))
    assert all(card["message"] for card in seller_view["items"])
    assert all(card["capabilities"] == ["accept"] for card in seller_view["items"])

    own_view = _data(client.get(f"/api/v1/items/{item_id}/bids", headers=_login(client, first)))
    mine = next(card for card in own_view["items"] if card["bid_price"] == "100.00")
    other = next(card for card in own_view["items"] if card["bid_price"] == "140.00")
    assert mine["message"]
    assert other["message"] is None


def test_accept_creates_order_and_reserves_item(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    low = user_factory()
    high = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id)
    _data(_bid(client, _login(client, low), item_id, bid_price="100.00"))
    accepted = _data(_bid(client, _login(client, high), item_id, bid_price="150.00"))

    resp = client.post(
        f"/api/v1/bids/{accepted['bid']['id']}/accept",
        headers=_login(client, seller),
        json={},
    )
    data = _data(resp)

    assert data["status"] == "ACCEPTED"
    assert data["item_status"] == "RESERVED"
    assert data["deal_price"] == "150.00"
    assert data["order_no"].startswith("OD")
    with session_factory() as session:
        order = session.get(TradeOrder, data["order_id"])
        assert order is not None
        assert order.status == OrderStatus.RESERVED
        assert str(order.deal_price) == "150.00"
        assert order.buyer_id == high.id
        assert order.seller_id == seller.id
        statuses = {bid.buyer_id: bid.status for bid in session.scalars(select(TradeBid)).all()}
        assert statuses == {low.id: BidStatus.REJECTED, high.id: BidStatus.ACCEPTED}
        item = session.get(Item, item_id)
        assert item is not None and item.status == ItemStatus.RESERVED

    conflict = _bid(client, _login(client, low), item_id, bid_price="200.00")
    assert conflict.json()["code"] == 40901


def test_accept_non_highest_requires_reason(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    low = user_factory()
    high = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id)
    chosen = _data(_bid(client, _login(client, low), item_id, bid_price="100.00"))
    _data(_bid(client, _login(client, high), item_id, bid_price="150.00"))
    headers = _login(client, seller)

    missing = client.post(f"/api/v1/bids/{chosen['bid']['id']}/accept", headers=headers, json={})
    assert missing.status_code == 400
    assert missing.json()["code"] == 40001
    assert "理由" in missing.json()["message"]

    ok = client.post(
        f"/api/v1/bids/{chosen['bid']['id']}/accept",
        headers=headers,
        json={"reason": "买家先约好时间，优先履约"},
    )
    data = _data(ok)
    assert data["status"] == "ACCEPTED"
    assert data["reason"] == "买家先约好时间，优先履约"
    with session_factory() as session:
        remark = session.scalar(
            select(ItemStatusLog.remark).where(ItemStatusLog.item_id == item_id).order_by(ItemStatusLog.id.desc())
        )
    assert remark is not None and "非最高价" in remark


def test_only_seller_can_accept(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id)
    bid = _data(_bid(client, _login(client, buyer), item_id))

    resp = client.post(f"/api/v1/bids/{bid['bid']['id']}/accept", headers=_login(client, buyer), json={})

    assert resp.status_code == 403
    assert resp.json()["code"] == 40301


def test_bid_message_with_contact_is_rejected(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id)

    resp = _bid(client, _login(client, buyer), item_id, message="想要，电话 13800001111 联系我")

    assert resp.json()["code"] == 40001
    assert "手机号" in resp.json()["message"]


def test_bid_trade_time_must_be_future(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id)

    resp = _bid(client, _login(client, buyer), item_id, trade_at=(utcnow() - timedelta(hours=1)).isoformat())

    assert resp.json()["code"] == 40001
    assert "晚于当前时间" in resp.json()["message"]


def test_my_bids_lists_bid_with_order(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
    refs: dict[str, int],
) -> None:
    seller = user_factory()
    buyer = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id)
    bid = _data(_bid(client, _login(client, buyer), item_id, bid_price="130.00"))
    client.post(f"/api/v1/bids/{bid['bid']['id']}/accept", headers=_login(client, seller), json={})

    data = _data(client.get("/api/v1/bids/mine", headers=_login(client, buyer)))

    assert data["total"] == 1
    card = data["items"][0]
    assert card["status"] == "ACCEPTED"
    assert card["item"]["id"] == item_id
    assert card["item"]["bid_count"] == 1
    assert card["order"]["deal_price"] == "130.00"
    assert card["order"]["status"] == "RESERVED"


def test_my_bids_rejects_unknown_status(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
) -> None:
    buyer = user_factory()

    resp = client.get("/api/v1/bids/mine?status=UNKNOWN", headers=_login(client, buyer))

    assert resp.json()["code"] == 40001
