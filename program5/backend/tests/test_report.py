from collections.abc import Callable
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.timeutil import utcnow
from app.models.audit import AuditLog
from app.models.item import Item, ItemStatus, ItemType
from app.models.reference import Campus, Category
from app.models.report import ReportStatus
from app.models.user import User, UserRole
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
        trade = Category(name="数码电子", scope="trade", sort_order=1)
        session.add_all([campus, trade])
        session.commit()
        return {"campus": campus.id, "cat_trade": trade.id}


def _mk_sale(session_factory: sessionmaker[Session], refs: dict[str, int], publisher_id: int, no: str) -> int:
    with session_factory() as session:
        item = Item(
            item_no=no,
            type=ItemType.SALE,
            title="急售自行车一辆",
            category_id=refs["cat_trade"],
            campus_id=refs["campus"],
            location_text="南门车棚",
            happened_at=utcnow() - timedelta(days=1),
            price="300.00",
            negotiable=True,
            description="毕业离校急售，车况良好，可当面看车，非诚勿扰。",
            status=ItemStatus.ON_SALE,
            publisher_id=publisher_id,
            view_count=0,
            expire_at=utcnow() + timedelta(days=10),
            published_at=utcnow(),
        )
        session.add(item)
        session.commit()
        return item.id


def _submit(client: TestClient, headers: dict[str, str], item_id: int, description: str = "该商品描述与实际严重不符，疑似诈骗，请核实处理。"):
    return client.post(
        "/api/v1/reports",
        headers=headers,
        json={
            "target_type": "ITEM",
            "target_id": item_id,
            "reason_type": "FRAUD",
            "description": description,
            "evidence": ["/uploads/demo/evidence.jpg"],
        },
    )


def test_submit_report_and_duplicate_block(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
) -> None:
    refs = _refs(session_factory)
    seller = user_factory()
    reporter = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id, "TR2026121700101")
    headers = _login(client, reporter)

    created = _data(_submit(client, headers, item_id))
    assert created["report_no"].startswith("RP")
    assert created["status"] == "PENDING"

    duplicate = _submit(client, headers, item_id)
    assert duplicate.json()["code"] == 40902
    assert duplicate.json()["data"]["report_no"] == created["report_no"]

    detail = _data(client.get(f"/api/v1/items/{item_id}", headers=headers))
    assert detail["my_report"]["report_no"] == created["report_no"]


def test_report_validations(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
) -> None:
    refs = _refs(session_factory)
    seller = user_factory()
    reporter = user_factory()
    item_id = _mk_sale(session_factory, refs, seller.id, "TR2026121700102")
    headers = _login(client, reporter)

    short = _submit(client, headers, item_id, "太短")
    assert short.json()["code"] == 42201

    own = _submit(client, _login(client, seller), item_id)
    assert own.json()["code"] == 40001


def test_admin_accept_and_handle_report(
    client: TestClient,
    session_factory: sessionmaker[Session],
    user_factory: Callable[..., SeededUser],
) -> None:
    refs = _refs(session_factory)
    seller = user_factory()
    reporter = user_factory()
    auditor = user_factory(role=UserRole.AUDITOR)
    item_id = _mk_sale(session_factory, refs, seller.id, "TR2026121700103")

    created = _data(_submit(client, _login(client, reporter), item_id))
    auditor_headers = _login(client, auditor)

    listing = _data(client.get("/api/v1/admin/reports", headers=auditor_headers))
    assert listing["total"] == 1
    report_id = listing["items"][0]["id"]
    assert listing["items"][0]["target_report_count"] == 1

    accepted = _data(client.post(f"/api/v1/admin/reports/{report_id}/accept", headers=auditor_headers))
    assert accepted["status"] == "PROCESSING"

    missing_note = client.post(
        f"/api/v1/admin/reports/{report_id}/handle",
        headers=auditor_headers,
        json={"action_taken": "REMOVE", "note": ""},
    )
    assert missing_note.json()["code"] == 42201

    handled = _data(
        client.post(
            f"/api/v1/admin/reports/{report_id}/handle",
            headers=auditor_headers,
            json={"action_taken": "REMOVE", "note": "核实为虚假信息，违规下架"},
        )
    )
    assert handled["status"] == ReportStatus.RESOLVED.value

    with session_factory() as session:
        item = session.get(Item, item_id)
        assert item.status == ItemStatus.REMOVED
        seller_row = session.get(User, seller.id)
        assert seller_row.violation_count == 1
        actions = [row.action for row in session.scalars(select(AuditLog)).all()]
        assert "report.handle" in actions

    # 举报人与被处置方都收到通知
    assert _data(client.get("/api/v1/notifications", headers=_login(client, reporter)))["unread"] >= 1
    assert _data(client.get("/api/v1/notifications", headers=_login(client, seller)))["unread"] >= 1

    # 已处置工单不可重复处置
    again = client.post(
        f"/api/v1/admin/reports/{report_id}/handle",
        headers=auditor_headers,
        json={"action_taken": "WARN", "note": "重复处置"},
    )
    assert again.json()["code"] == 40901

    # 审核员无权访问管理员专属接口（垂直越权）
    forbidden = client.get("/api/v1/admin/users", headers=auditor_headers)
    assert forbidden.json()["code"] == 40301

    normal = user_factory()
    assert client.get("/api/v1/admin/reports", headers=_login(client, normal)).json()["code"] == 40301
    assert auditor_headers
