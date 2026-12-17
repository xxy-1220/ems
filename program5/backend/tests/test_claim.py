from collections.abc import Callable
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from app.core.timeutil import utcnow
from app.models.item import Item, ItemStatus, ItemType
from app.models.reference import Campus, Category
from tests.conftest import SeededUser


def _login(client: TestClient, user: SeededUser) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"student_no": user.student_no, "password": user.password})
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


@pytest.fixture()
def refs(session_factory: sessionmaker[Session]) -> dict[str, int]:
    with session_factory() as session:
        campus = Campus(name="主校区", sort_order=1)
        lost = Category(name="校园卡", scope="lost", sort_order=1)
        trade = Category(name="数码电子", scope="trade", sort_order=2)
        session.add_all([campus, lost, trade])
        session.commit()
        return {"campus": campus.id, "cat_lost": lost.id, "cat_trade": trade.id}


def _mk_item(
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
    publisher_id: int,
    *,
    item_type: ItemType = ItemType.LOST,
    status: ItemStatus = ItemStatus.PUBLISHED,
    verify_question: str | None = None,
    verify_answer_hash: str | None = None,
    item_no: str = "LF2026121700001",
) -> int:
    with session_factory() as session:
        item = Item(
            item_no=item_no,
            type=item_type,
            title="丢失一张校园卡",
            category_id=refs["cat_trade"] if item_type == ItemType.SALE else refs["cat_lost"],
            campus_id=refs["campus"],
            location_text="一食堂二楼",
            happened_at=utcnow() - timedelta(days=1),
            price="20.00" if item_type == ItemType.SALE else None,
            description="蓝色卡套，内有一张校园卡和门禁卡，捡到请联系我，非常感谢。",
            verify_question=verify_question,
            verify_answer_hash=verify_answer_hash,
            status=status,
            publisher_id=publisher_id,
            view_count=0,
            expire_at=utcnow() + timedelta(days=6),
            published_at=utcnow(),
        )
        session.add(item)
        session.commit()
        return item.id


def _payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "description": "卡套里有一张校园卡和一张门禁卡，卡面姓名是本人，可提供学号后四位核对。",
        "features": "蓝色卡套，右下角有磨损",
        "evidence_images": ["/uploads/2026/12/a.jpg"],
    }
    payload.update(overrides)
    return payload


def _apply(client: TestClient, headers: dict[str, str], item_id: int, **overrides: object):
    return client.post(f"/api/v1/items/{item_id}/claims", headers=headers, json=_payload(**overrides))


def test_apply_success_turns_item_claiming(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner, applicant = user_factory(), user_factory()
    item_id = _mk_item(session_factory, refs, owner.id)
    headers = _login(client, applicant)

    resp = _apply(client, headers, item_id)
    assert resp.status_code == 201
    data = resp.json()["data"]
    assert data["status"] == "WAIT"
    assert data["item_status"] == "CLAIMING"
    assert data["answer_correct"] is None

    detail = client.get(f"/api/v1/items/{item_id}", headers=headers).json()["data"]
    assert detail["status"] == "CLAIMING"
    assert detail["claim_count"] == 1
    assert detail["my_claim"]["status"] == "WAIT"
    assert "claim" not in detail["capabilities"]


def test_apply_rejects_invalid_targets(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner, applicant = user_factory(), user_factory()
    sale_id = _mk_item(session_factory, refs, owner.id, item_type=ItemType.SALE, item_no="TR2026121700001")
    closed_id = _mk_item(session_factory, refs, owner.id, status=ItemStatus.CLOSED, item_no="LF2026121700002")
    own_id = _mk_item(session_factory, refs, applicant.id, item_no="LF2026121700003")
    headers = _login(client, applicant)

    sale = _apply(client, headers, sale_id)
    assert sale.status_code == 400 and sale.json()["code"] == 40001
    closed = _apply(client, headers, closed_id)
    assert closed.status_code == 409 and closed.json()["code"] == 40901
    own = _apply(client, headers, own_id)
    assert own.status_code == 400 and own.json()["code"] == 40001
    missing = _apply(client, headers, 9999)
    assert missing.status_code == 404


def test_apply_requires_enough_description(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner, applicant = user_factory(), user_factory()
    item_id = _mk_item(session_factory, refs, owner.id)
    resp = _apply(client, _login(client, applicant), item_id, description="太短了")
    assert resp.status_code == 422
    assert resp.json()["code"] == 42201
    too_many = _apply(
        client,
        _login(client, applicant),
        item_id,
        evidence_images=["/uploads/a.jpg", "/uploads/b.jpg", "/uploads/c.jpg", "/uploads/d.jpg"],
    )
    assert too_many.status_code == 422


def test_verify_question(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    from app.core.security import hash_answer

    owner, applicant = user_factory(), user_factory()
    item_id = _mk_item(
        session_factory,
        refs,
        owner.id,
        verify_question="卡套颜色？",
        verify_answer_hash=hash_answer("蓝色"),
    )
    headers = _login(client, applicant)
    assert _apply(client, headers, item_id).status_code == 400
    wrong = _apply(client, headers, item_id, answer="红色")
    assert wrong.status_code == 400 and "验证" in wrong.json()["message"]
    right = _apply(client, headers, item_id, answer="蓝色")
    assert right.status_code == 201
    assert right.json()["data"]["answer_correct"] is True


def test_only_one_wait_claim_per_item(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner, first, second = user_factory(), user_factory(), user_factory()
    item_id = _mk_item(session_factory, refs, owner.id)
    assert _apply(client, _login(client, first), item_id).status_code == 201
    dup = _apply(client, _login(client, second), item_id)
    assert dup.status_code == 409 and dup.json()["code"] == 40902


def test_apply_limit_after_rejections(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner, applicant = user_factory(), user_factory()
    item_id = _mk_item(session_factory, refs, owner.id)
    owner_headers = _login(client, owner)
    headers = _login(client, applicant)

    for _ in range(2):
        claim_id = _apply(client, headers, item_id).json()["data"]["claim_id"]
        rejected = client.post(
            f"/api/v1/claims/{claim_id}/reject", headers=owner_headers, json={"reason": "特征不符"}
        )
        assert rejected.status_code == 200
    third = _apply(client, headers, item_id)
    assert third.status_code == 400 and "最多申请" in third.json()["message"]


def test_owner_list_and_phone_masking(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner, applicant, stranger = user_factory(), user_factory(), user_factory()
    item_id = _mk_item(session_factory, refs, owner.id)
    _apply(client, _login(client, applicant), item_id)

    stranger_resp = client.get(f"/api/v1/items/{item_id}/claims", headers=_login(client, stranger))
    assert stranger_resp.status_code == 403 and stranger_resp.json()["code"] == 40301

    data = client.get(f"/api/v1/items/{item_id}/claims", headers=_login(client, owner)).json()["data"]
    assert data["total"] == 1
    claim = data["items"][0]
    assert claim["status"] == "WAIT"
    assert claim["applicant"]["phone"] is None
    assert claim["applicant"]["phone_masked"].startswith("****")
    assert set(claim["capabilities"]) == {"approve", "reject"}


def test_approve_flow_and_phone_reveal(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner, applicant = user_factory(), user_factory()
    item_id = _mk_item(session_factory, refs, owner.id)
    claim_id = _apply(client, _login(client, applicant), item_id).json()["data"]["claim_id"]
    owner_headers = _login(client, owner)

    resp = client.post(f"/api/v1/claims/{claim_id}/approve", headers=owner_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["status"] == "APPROVED"
    assert data["item_status"] == "TO_HANDOVER"
    assert data["handover"]["counterpart_phone"]
    assert data["handover"]["expire_hours"] == 48
    assert data["rejected_claims"] == []

    owner_list = client.get(f"/api/v1/items/{item_id}/claims", headers=owner_headers).json()["data"]
    assert owner_list["items"][0]["applicant"]["phone"]

    mine = client.get("/api/v1/claims/mine", headers=_login(client, applicant)).json()["data"]
    assert mine["items"][0]["publisher"]["phone"]
    assert "receive" in mine["items"][0]["capabilities"]

    # 重复审批返回冲突
    again = client.post(f"/api/v1/claims/{claim_id}/approve", headers=owner_headers)
    assert again.status_code == 409 and again.json()["code"] == 40901


def test_reject_requires_reason_and_restores_item(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner, applicant = user_factory(), user_factory()
    item_id = _mk_item(session_factory, refs, owner.id)
    claim_id = _apply(client, _login(client, applicant), item_id).json()["data"]["claim_id"]
    owner_headers = _login(client, owner)

    empty = client.post(f"/api/v1/claims/{claim_id}/reject", headers=owner_headers, json={"reason": ""})
    assert empty.status_code == 422

    resp = client.post(f"/api/v1/claims/{claim_id}/reject", headers=owner_headers, json={"reason": "特征不符"})
    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "REJECTED"
    assert resp.json()["data"]["item_status"] == "PUBLISHED"

    claims = client.get(f"/api/v1/items/{item_id}/claims", headers=owner_headers).json()["data"]
    assert claims["items"][0]["reject_reason"] == "特征不符"


def test_review_forbidden_for_non_owner(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner, applicant, stranger = user_factory(), user_factory(), user_factory()
    item_id = _mk_item(session_factory, refs, owner.id)
    claim_id = _apply(client, _login(client, applicant), item_id).json()["data"]["claim_id"]
    resp = client.post(f"/api/v1/claims/{claim_id}/approve", headers=_login(client, stranger))
    assert resp.status_code == 403 and resp.json()["code"] == 40301


def test_withdraw_and_cooldown(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner, applicant, stranger = user_factory(), user_factory(), user_factory()
    item_id = _mk_item(session_factory, refs, owner.id)
    claim_id = _apply(client, _login(client, applicant), item_id).json()["data"]["claim_id"]

    forbidden = client.post(f"/api/v1/claims/{claim_id}/withdraw", headers=_login(client, stranger))
    assert forbidden.status_code == 403

    headers = _login(client, applicant)
    resp = client.post(f"/api/v1/claims/{claim_id}/withdraw", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "CANCELED"
    assert resp.json()["data"]["item_status"] == "PUBLISHED"

    again = _apply(client, headers, item_id)
    assert again.status_code == 400 and "24 小时" in again.json()["message"]

    mine = client.get("/api/v1/claims/mine", headers=headers).json()["data"]
    assert mine["items"][0]["status"] == "CANCELED"
    assert mine["items"][0]["capabilities"] == []


def test_handover_both_sides_finish_returned(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner, applicant = user_factory(), user_factory()
    item_id = _mk_item(session_factory, refs, owner.id)
    applicant_headers = _login(client, applicant)
    owner_headers = _login(client, owner)
    claim_id = _apply(client, applicant_headers, item_id).json()["data"]["claim_id"]
    client.post(f"/api/v1/claims/{claim_id}/approve", headers=owner_headers)

    # 权限：申请人不能点「已交付」，发布者不能点「已收到」
    wrong = client.post(
        f"/api/v1/claims/{claim_id}/handover",
        headers=applicant_headers,
        json={"action": "DELIVER", "place": "图书馆门口", "time": "2026-12-18T02:00:00Z"},
    )
    assert wrong.status_code == 403

    missing = client.post(
        f"/api/v1/claims/{claim_id}/handover", headers=applicant_headers, json={"action": "RECEIVE"}
    )
    assert missing.status_code == 400

    received = client.post(
        f"/api/v1/claims/{claim_id}/handover",
        headers=applicant_headers,
        json={"action": "RECEIVE", "place": "图书馆门口", "time": "2026-12-18T02:00:00Z"},
    )
    assert received.status_code == 200
    assert received.json()["data"]["settle_mode"] is None
    assert received.json()["data"]["item_status"] == "TO_HANDOVER"

    delivered = client.post(
        f"/api/v1/claims/{claim_id}/handover",
        headers=owner_headers,
        json={"action": "DELIVER", "place": "图书馆门口", "time": "2026-12-18T02:00:00Z"},
    )
    assert delivered.status_code == 200
    data = delivered.json()["data"]
    assert data["settle_mode"] == "BOTH"
    assert data["item_status"] == "RETURNED"
    assert data["handover"]["deliver_confirmed_at"]
    assert data["handover"]["receive_confirmed_at"]

    repeat = client.post(
        f"/api/v1/claims/{claim_id}/handover",
        headers=owner_headers,
        json={"action": "DELIVER", "place": "图书馆门口", "time": "2026-12-18T02:00:00Z"},
    )
    assert repeat.status_code == 409


def test_review_conflict_when_item_status_changed(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner, applicant = user_factory(), user_factory()
    item_id = _mk_item(session_factory, refs, owner.id)
    claim_id = _apply(client, _login(client, applicant), item_id).json()["data"]["claim_id"]
    with session_factory() as session:
        session.execute(update(Item).where(Item.id == item_id).values(status=ItemStatus.CLOSED))
        session.commit()

    resp = client.post(f"/api/v1/claims/{claim_id}/approve", headers=_login(client, owner))
    assert resp.status_code == 409 and resp.json()["code"] == 40901


def test_mine_filters(
    client: TestClient,
    user_factory: Callable[..., SeededUser],
    session_factory: sessionmaker[Session],
    refs: dict[str, int],
) -> None:
    owner, applicant = user_factory(), user_factory()
    item_a = _mk_item(session_factory, refs, owner.id, item_no="LF2026121700011")
    item_b = _mk_item(session_factory, refs, owner.id, item_no="LF2026121700012")
    headers = _login(client, applicant)
    _apply(client, headers, item_a)
    _apply(client, headers, item_b)

    all_claims = client.get("/api/v1/claims/mine", headers=headers).json()["data"]
    assert all_claims["total"] == 2
    filtered = client.get(f"/api/v1/claims/mine?item_id={item_a}", headers=headers).json()["data"]
    assert filtered["total"] == 1
    assert filtered["items"][0]["item"]["id"] == item_a
    assert client.get("/api/v1/claims/mine", headers=headers, params={"status": "APPROVED"}).json()["data"]["total"] == 0
