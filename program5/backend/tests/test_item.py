from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import BizError
from app.core.response import ErrorCode
from app.models.item import Item, ItemStatus, ItemStatusLog, ItemType
from app.models.reference import Campus, Category
from app.models.user import User, UserStatus
from app.schemas.item import ItemUpsertRequest
from app.services import item as item_service
from tests.conftest import SeededUser


def _login(client: TestClient, user: SeededUser) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"student_no": user.student_no, "password": user.password})
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


@pytest.fixture()
def refs(session_factory: sessionmaker[Session]) -> dict[str, int]:
    with session_factory() as session:
        campus = Campus(name="主校区", sort_order=1)
        campus_other = Campus(name="东校区", sort_order=2)
        lost_category = Category(name="校园卡", scope="lost", sort_order=1)
        trade_category = Category(name="数码电子", scope="trade", sort_order=2)
        session.add_all([campus, campus_other, lost_category, trade_category])
        session.commit()
        return {
            "campus": campus.id,
            "campus_other": campus_other.id,
            "cat_lost": lost_category.id,
            "cat_trade": trade_category.id,
        }


def _lost_payload(refs: dict[str, int], **overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "type": "LOST",
        "title": "丢失一张校园卡",
        "category_id": refs["cat_lost"],
        "campus_id": refs["campus"],
        "location_text": "一食堂二楼",
        "happened_at": (datetime.now(UTC) - timedelta(hours=2)).isoformat(),
        "description": "蓝色卡套，内有一张校园卡和门禁卡，捡到请联系我，谢谢！",
        "submit": True,
    }
    payload.update(overrides)
    return payload


def _sale_payload(refs: dict[str, int], **overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "type": "SALE",
        "title": "出二手自行车一辆",
        "category_id": refs["cat_trade"],
        "campus_id": refs["campus"],
        "location_text": "南门车棚",
        "description": "骑了两年，刹车与轮胎都刚换过，可当面验车，价格可小刀。",
        "price": "320.00",
        "item_condition": "LIGHT_USED",
        "submit": True,
    }
    payload.update(overrides)
    return payload


def _force_status(session_factory: sessionmaker[Session], item_id: int, status: ItemStatus) -> None:
    with session_factory() as session:
        session.execute(update(Item).where(Item.id == item_id).values(status=status))
        session.commit()


def _create(client: TestClient, headers: dict[str, str], payload: dict[str, object]):
    return client.post("/api/v1/items", headers=headers, json=payload)


def test_create_draft_then_submit(
    client: TestClient, user_factory: Callable[..., SeededUser], refs: dict[str, int]
) -> None:
    user = user_factory()
    headers = _login(client, user)

    draft = _create(client, headers, _lost_payload(refs, submit=False))
    assert draft.status_code == 201
    data = draft.json()["data"]
    assert data["status"] == "DRAFT"
    assert data["item_no"].startswith("LF")
    assert len(data["item_no"]) == 2 + 8 + 4

    submitted = _create(client, headers, _lost_payload(refs))
    assert submitted.status_code == 201
    assert submitted.json()["data"]["status"] == "PENDING"

    mine = client.get("/api/v1/items/mine", headers=headers)
    assert mine.status_code == 200
    body = mine.json()["data"]
    assert body["total"] == 2
    assert body["items"][0]["status"] == "PENDING"


def test_sale_requires_price_and_condition(
    client: TestClient, user_factory: Callable[..., SeededUser], refs: dict[str, int]
) -> None:
    headers = _login(client, user_factory())

    no_price = _create(client, headers, _sale_payload(refs, price=None))
    assert no_price.status_code == 400
    assert no_price.json()["code"] == 40001

    no_condition = _create(client, headers, _sale_payload(refs, item_condition=None))
    assert no_condition.status_code == 400
    assert no_condition.json()["code"] == 40001

    zero_price = _create(client, headers, _sale_payload(refs, price="0"))
    assert zero_price.status_code == 422
    assert zero_price.json()["code"] == 42201


def test_price_rules(
    client: TestClient, user_factory: Callable[..., SeededUser], refs: dict[str, int]
) -> None:
    headers = _login(client, user_factory())

    original_lower = _create(client, headers, _sale_payload(refs, price="400.00", original_price="300.00"))
    assert original_lower.status_code == 400
    assert "原价不能低于标价" in original_lower.json()["message"]

    high = _create(client, headers, _sale_payload(refs, price="900.00", original_price="200.00"))
    assert high.status_code == 400
    assert "3 倍" in high.json()["message"]

    confirmed = _create(
        client,
        headers,
        _sale_payload(refs, price="900.00", original_price="200.00", confirm_high_price=True),
    )
    assert confirmed.status_code == 201


def test_title_and_description_validation(
    client: TestClient, user_factory: Callable[..., SeededUser], refs: dict[str, int]
) -> None:
    headers = _login(client, user_factory())

    short_title = _create(client, headers, _lost_payload(refs, title="丢了卡"))
    assert short_title.status_code == 422

    symbol_title = _create(client, headers, _lost_payload(refs, title="！！！！！！！！"))
    assert symbol_title.status_code == 400
    assert symbol_title.json()["code"] == 40001

    short_desc = _create(client, headers, _lost_payload(refs, description="太短了太短了太短了"))
    assert short_desc.status_code == 422


def test_happened_at_cannot_be_future(
    client: TestClient, user_factory: Callable[..., SeededUser], refs: dict[str, int]
) -> None:
    headers = _login(client, user_factory())
    future = (datetime.now(UTC) + timedelta(hours=3)).isoformat()
    resp = _create(client, headers, _lost_payload(refs, happened_at=future))
    assert resp.status_code == 400
    assert "时间不能晚于当前时间" in resp.json()["message"]

    missing = _create(client, headers, _lost_payload(refs, happened_at=None))
    assert missing.status_code == 400


def test_category_scope_must_match_type(
    client: TestClient, user_factory: Callable[..., SeededUser], refs: dict[str, int]
) -> None:
    headers = _login(client, user_factory())
    resp = _create(client, headers, _lost_payload(refs, category_id=refs["cat_trade"]))
    assert resp.status_code == 400
    assert "分类" in resp.json()["message"]


def test_images_validation_and_order(
    client: TestClient, user_factory: Callable[..., SeededUser], refs: dict[str, int]
) -> None:
    headers = _login(client, user_factory())

    too_many = [{"url": f"/uploads/2026/12/{index}.jpg"} for index in range(10)]
    assert _create(client, headers, _lost_payload(refs, images=too_many)).status_code == 422

    bad_url = _create(client, headers, _lost_payload(refs, images=[{"url": "javascript:alert(1)"}]))
    assert bad_url.status_code == 400

    ok = _create(
        client,
        headers,
        _lost_payload(
            refs,
            images=[
                {"url": "/uploads/2026/12/a.jpg", "width": 1600, "height": 900},
                {"url": "/uploads/2026/12/b.jpg"},
            ],
        ),
    )
    assert ok.status_code == 201
    detail = client.get(f"/api/v1/items/{ok.json()['data']['id']}", headers=headers).json()["data"]
    assert [image["url"] for image in detail["images"]] == ["/uploads/2026/12/a.jpg", "/uploads/2026/12/b.jpg"]
    assert detail["cover_url"] == "/uploads/2026/12/a.jpg"


def test_duplicate_publish_gives_hint(
    client: TestClient, user_factory: Callable[..., SeededUser], refs: dict[str, int]
) -> None:
    headers = _login(client, user_factory())
    first = _create(client, headers, _lost_payload(refs))
    assert first.json()["data"]["duplicate_hint"] is None

    second = _create(client, headers, _lost_payload(refs))
    assert second.status_code == 201
    assert second.json()["data"]["duplicate_hint"]


def test_publish_daily_limit(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    user = user_factory()
    headers = _login(client, user)

    for index in range(10):
        _create(client, headers, _lost_payload(refs, title=f"丢失物品第{index}号"))
    over_limit = _create(client, headers, _lost_payload(refs, title="第十一条发布"))
    assert over_limit.status_code == 429
    assert over_limit.json()["code"] == 42901


def test_detail_visibility_and_view_count(
    client: TestClient, user_factory: Callable[..., SeededUser], refs: dict[str, int],
    session_factory: sessionmaker[Session],
) -> None:
    owner = user_factory()
    owner_headers = _login(client, owner)
    item_id = _create(client, owner_headers, _lost_payload(refs)).json()["data"]["id"]

    hidden = client.get(f"/api/v1/items/{item_id}")
    assert hidden.status_code == 404
    assert hidden.json()["code"] == 40401

    assert client.get(f"/api/v1/items/{item_id}", headers=owner_headers).status_code == 200

    _force_status(session_factory, item_id, ItemStatus.PUBLISHED)
    public = client.get(f"/api/v1/items/{item_id}")
    assert public.status_code == 200
    first_count = public.json()["data"]["view_count"]
    second = client.get(f"/api/v1/items/{item_id}")
    assert second.json()["data"]["view_count"] == first_count + 1


def test_capabilities_by_viewer(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner = user_factory()
    visitor = user_factory()
    owner_headers = _login(client, owner)
    visitor_headers = _login(client, visitor)
    item_id = _create(client, owner_headers, _lost_payload(refs)).json()["data"]["id"]

    owner_view = client.get(f"/api/v1/items/{item_id}", headers=owner_headers).json()["data"]
    assert "withdraw" in owner_view["capabilities"]
    assert "edit" in owner_view["capabilities"]

    _force_status(session_factory, item_id, ItemStatus.PUBLISHED)
    visitor_view = client.get(f"/api/v1/items/{item_id}", headers=visitor_headers).json()["data"]
    assert visitor_view["capabilities"] == ["claim", "report"]
    owner_profile = client.get("/api/v1/users/me", headers=owner_headers).json()["data"]
    assert visitor_view["publisher"]["nickname"] == owner_profile["nickname"]


def test_update_moves_back_to_pending(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner = user_factory()
    headers = _login(client, owner)
    item_id = _create(client, headers, _sale_payload(refs)).json()["data"]["id"]

    _force_status(session_factory, item_id, ItemStatus.ON_SALE)
    edited = client.patch(
        f"/api/v1/items/{item_id}",
        headers=headers,
        json=_sale_payload(refs, title="出二手自行车一辆（已换胎）", price="300.00"),
    )
    assert edited.status_code == 200
    assert edited.json()["data"]["status"] == "PENDING"

    # 待审核态编辑不提交 => 撤回为草稿
    pending_id = _create(client, headers, _sale_payload(refs, title="出二手台灯一盏")).json()["data"]["id"]
    withdrawn = client.patch(
        f"/api/v1/items/{pending_id}",
        headers=headers,
        json=_sale_payload(refs, title="出二手台灯一盏", submit=False),
    )
    assert withdrawn.status_code == 200
    assert withdrawn.json()["data"]["status"] == "DRAFT"


def test_update_rejects_type_change_and_others_item(
    client: TestClient, user_factory: Callable[..., SeededUser], refs: dict[str, int]
) -> None:
    owner = user_factory()
    other = user_factory()
    owner_headers = _login(client, owner)
    other_headers = _login(client, other)
    item_id = _create(client, owner_headers, _lost_payload(refs)).json()["data"]["id"]

    type_changed = client.patch(
        f"/api/v1/items/{item_id}", headers=owner_headers, json=_sale_payload(refs)
    )
    assert type_changed.status_code == 400

    forbidden = client.patch(
        f"/api/v1/items/{item_id}", headers=other_headers, json=_lost_payload(refs)
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["code"] == 40301


def test_concurrent_update_returns_40901(
    session_factory: sessionmaker[Session], user_factory: Callable[..., SeededUser], refs: dict[str, int]
) -> None:
    user = user_factory()
    with session_factory() as session:
        publisher = session.get(User, user.id)
        created = item_service.create(session, publisher, ItemUpsertRequest(**_lost_payload(refs)))
        item_id = created["id"]

    # 两个会话读到同一版本，先提交的一方生效，另一方必须得到 40901
    with session_factory() as first, session_factory() as second:
        stale_user = first.get(User, user.id)
        first.get(Item, item_id)
        item_service.withdraw(second, second.get(User, user.id), item_id)
        with pytest.raises(BizError) as excinfo:
            item_service.withdraw(first, stale_user, item_id)
        assert excinfo.value.code == ErrorCode.STATE_CONFLICT


def test_actions_follow_state_machine(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner = user_factory()
    headers = _login(client, owner)

    lost_id = _create(client, headers, _lost_payload(refs)).json()["data"]["id"]
    _force_status(session_factory, lost_id, ItemStatus.PUBLISHED)
    no_reason = client.post(f"/api/v1/items/{lost_id}/close", headers=headers, json={})
    assert no_reason.status_code == 400
    closed = client.post(f"/api/v1/items/{lost_id}/close", headers=headers, json={"reason": "已找回"})
    assert closed.status_code == 200
    assert closed.json()["data"]["status"] == "CLOSED"

    # 失物不可下架，二手不可关闭
    assert client.post(f"/api/v1/items/{lost_id}/offline", headers=headers, json={"reason": "x"}).status_code == 409

    sale_id = _create(client, headers, _sale_payload(refs)).json()["data"]["id"]
    _force_status(session_factory, sale_id, ItemStatus.ON_SALE)
    assert client.post(f"/api/v1/items/{sale_id}/close", headers=headers, json={"reason": "x"}).status_code == 409
    offline = client.post(f"/api/v1/items/{sale_id}/offline", headers=headers, json={"reason": "暂时不卖了"})
    assert offline.status_code == 200
    assert offline.json()["data"]["status"] == "OFF_SHELF"

    # 重新发布生成一条新信息并直接进入待审核
    reposted = client.post(f"/api/v1/items/{sale_id}/repost", headers=headers)
    assert reposted.status_code == 200
    assert reposted.json()["data"]["status"] == "PENDING"
    assert reposted.json()["data"]["id"] != sale_id


def test_withdraw_and_delete_pending_draft(
    client: TestClient, user_factory: Callable[..., SeededUser], refs: dict[str, int]
) -> None:
    headers = _login(client, user_factory())
    item_id = _create(client, headers, _lost_payload(refs)).json()["data"]["id"]

    withdrawn = client.post(f"/api/v1/items/{item_id}/withdraw", headers=headers)
    assert withdrawn.status_code == 200
    assert withdrawn.json()["data"]["status"] == "DRAFT"

    deleted = client.delete(f"/api/v1/items/{item_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["data"]["deleted"] is True
    assert client.get(f"/api/v1/items/{item_id}", headers=headers).status_code == 404

    # 重复删除返回 40401（已删除）
    assert client.delete(f"/api/v1/items/{item_id}", headers=headers).status_code == 404


def test_verify_answer_is_hashed(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    headers = _login(client, user_factory())
    payload = _lost_payload(
        refs,
        type="FOUND",
        title="捡到一张校园卡",
        verify_question="学号后四位是？",
        verify_answer="8000",
    )
    item_id = _create(client, headers, payload).json()["data"]["id"]

    detail = client.get(f"/api/v1/items/{item_id}", headers=headers).json()["data"]
    assert detail["verify_question"] == "学号后四位是？"
    assert "verify_answer" not in detail

    with session_factory() as session:
        stored = session.get(Item, item_id)
        assert stored.verify_answer_hash is not None
        assert stored.verify_answer_hash != "8000"
        assert len(stored.verify_answer_hash) == 64

    missing_answer = _create(
        client, headers, _lost_payload(refs, type="FOUND", title="捡到雨伞一把", verify_question="颜色？")
    )
    assert missing_answer.status_code == 400


def test_mine_filters_and_pagination(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    headers = _login(client, user_factory())
    draft_id = _create(client, headers, _lost_payload(refs, submit=False)).json()["data"]["id"]
    pending_id = _create(client, headers, _lost_payload(refs, title="丢失耳机一副")).json()["data"]["id"]
    _force_status(session_factory, pending_id, ItemStatus.PUBLISHED)

    pending = client.get("/api/v1/items/mine?status=PENDING", headers=headers).json()["data"]
    assert pending["total"] == 0

    drafts = client.get("/api/v1/items/mine?status=DRAFT", headers=headers).json()["data"]
    assert [item["id"] for item in drafts["items"]] == [draft_id]

    published = client.get("/api/v1/items/mine?status=PUBLISHED&type=LOST", headers=headers).json()["data"]
    assert published["total"] == 1

    bad_status = client.get("/api/v1/items/mine?status=FOO", headers=headers)
    assert bad_status.status_code == 400

    page = client.get("/api/v1/items/mine?page=2&page_size=1", headers=headers).json()["data"]
    assert page["page"] == 2 and len(page["items"]) == 1


def test_banned_user_cannot_publish(
    client: TestClient, user_factory: Callable[..., SeededUser], refs: dict[str, int]
) -> None:
    banned = user_factory(status=UserStatus.BANNED)
    resp = _create(client, _login(client, banned), _lost_payload(refs))
    assert resp.status_code == 403
    assert resp.json()["code"] == 40302


def test_anonymous_cannot_publish(client: TestClient, refs: dict[str, int]) -> None:
    resp = client.post("/api/v1/items", json=_lost_payload(refs))
    assert resp.status_code == 401


def test_item_type_filter_maps_type_codes(
    client: TestClient, user_factory: Callable[..., SeededUser], refs: dict[str, int]
) -> None:
    headers = _login(client, user_factory())
    _create(client, headers, _lost_payload(refs))
    created = _create(client, headers, _sale_payload(refs)).json()["data"]
    assert created["item_no"].startswith("TR")

    trade_only = client.get("/api/v1/items/mine?type=SALE", headers=headers).json()["data"]
    assert trade_only["total"] == 1
    assert trade_only["items"][0]["type"] == ItemType.SALE.value


def test_status_log_written_on_transitions(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    headers = _login(client, user_factory())
    item_id = _create(client, headers, _lost_payload(refs)).json()["data"]["id"]
    client.post(f"/api/v1/items/{item_id}/withdraw", headers=headers)

    with session_factory() as session:
        logs = session.scalars(
            select(ItemStatusLog).where(ItemStatusLog.item_id == item_id).order_by(ItemStatusLog.id)
        ).all()
    assert [(log.from_status, log.to_status) for log in logs] == [
        (None, ItemStatus.PENDING),
        (ItemStatus.PENDING, ItemStatus.DRAFT),
    ]
