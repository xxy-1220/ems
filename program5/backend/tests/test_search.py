from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.timeutil import utcnow
from app.models.item import Item, ItemCondition, ItemStatus, ItemType
from app.models.reference import Campus, Category

NOW = utcnow()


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


def _add(
    session: Session,
    refs: dict[str, int],
    *,
    item_no: str,
    item_type: ItemType,
    title: str,
    description: str,
    location: str,
    campus_id: int,
    category_id: int,
    status: ItemStatus,
    published_days_ago: float | None,
    expire_days: int,
    price: str | None = None,
    condition: ItemCondition | None = None,
    deleted: bool = False,
) -> Item:
    published_at = None if published_days_ago is None else NOW - timedelta(days=published_days_ago)
    item = Item(
        item_no=item_no,
        type=item_type,
        title=title,
        category_id=category_id,
        campus_id=campus_id,
        location_text=location,
        happened_at=NOW - timedelta(days=1),
        price=price,
        item_condition=condition,
        description=description,
        status=status,
        publisher_id=1,
        view_count=0,
        expire_at=NOW + timedelta(days=expire_days),
        published_at=published_at,
        deleted_at=NOW if deleted else None,
    )
    session.add(item)
    return item


@pytest.fixture()
def dataset(session_factory: sessionmaker[Session], refs: dict[str, int]) -> dict[str, int]:
    """公开可见 5 条 + 不可见 3 条，覆盖状态、类型、价格与时间差异。"""
    with session_factory() as session:
        items = {
            "headset": _add(
                session,
                refs,
                item_no="LF2026060100001",
                item_type=ItemType.LOST,
                title="丢失黑色耳机",
                description="在图书馆三楼自习室丢失一副黑色蓝牙耳机，有收纳盒。",
                location="图书馆三楼",
                campus_id=refs["campus"],
                category_id=refs["cat_lost"],
                status=ItemStatus.PUBLISHED,
                published_days_ago=1,
                expire_days=6,
            ),
            "card": _add(
                session,
                refs,
                item_no="LF2026052200001",
                item_type=ItemType.FOUND,
                title="拾到校园卡一张",
                description="一食堂门口捡到校园卡，卡面姓名王同学，请失主联系。",
                location="一食堂门口",
                campus_id=refs["campus_other"],
                category_id=refs["cat_lost"],
                status=ItemStatus.PUBLISHED,
                published_days_ago=10,
                expire_days=2,
            ),
            "umbrella": _add(
                session,
                refs,
                item_no="LF2026060100002",
                item_type=ItemType.LOST,
                title="丢失雨伞",
                description="教学楼 B 座丢了一把黑色长柄雨伞，伞柄有贴纸。",
                location="教学楼B座",
                campus_id=refs["campus"],
                category_id=refs["cat_lost"],
                status=ItemStatus.DRAFT,
                published_days_ago=None,
                expire_days=7,
            ),
            "closed": _add(
                session,
                refs,
                item_no="LF2026053000001",
                item_type=ItemType.LOST,
                title="丢失水杯（已关闭）",
                description="已自行找回，关闭该信息，感谢关注。",
                location="体育馆",
                campus_id=refs["campus"],
                category_id=refs["cat_lost"],
                status=ItemStatus.CLOSED,
                published_days_ago=2,
                expire_days=5,
            ),
            "keyboard": _add(
                session,
                refs,
                item_no="TR2026053000001",
                item_type=ItemType.SALE,
                title="出二手机械键盘",
                description="87 键机械键盘，青轴，九成新，附赠键帽。",
                location="南门快递点",
                campus_id=refs["campus"],
                category_id=refs["cat_trade"],
                status=ItemStatus.ON_SALE,
                published_days_ago=2,
                expire_days=20,
                price="120.00",
                condition=ItemCondition.LIKE_NEW,
            ),
            "lamp": _add(
                session,
                refs,
                item_no="TR2026052900001",
                item_type=ItemType.SALE,
                title="出二手台灯",
                description="LED 护眼台灯，功能正常，可小刀，东校区自取。",
                location="东校区宿舍",
                campus_id=refs["campus_other"],
                category_id=refs["cat_trade"],
                status=ItemStatus.ON_SALE,
                published_days_ago=3,
                expire_days=18,
                price="30.00",
                condition=ItemCondition.USED,
            ),
            "monitor": _add(
                session,
                refs,
                item_no="TR2026051200001",
                item_type=ItemType.SALE,
                title="出 24 寸显示器",
                description="24 寸显示器，1080P，接口齐全，已售出。",
                location="南门快递点",
                campus_id=refs["campus"],
                category_id=refs["cat_trade"],
                status=ItemStatus.SOLD,
                published_days_ago=20,
                expire_days=5,
                price="300.00",
                condition=ItemCondition.USED,
            ),
            "pending": _add(
                session,
                refs,
                item_no="TR2026060100001",
                item_type=ItemType.SALE,
                title="出二手雨伞",
                description="折叠雨伞，轻便耐用，九成新。",
                location="宿舍楼下",
                campus_id=refs["campus"],
                category_id=refs["cat_trade"],
                status=ItemStatus.PENDING,
                published_days_ago=None,
                expire_days=15,
                price="10.00",
                condition=ItemCondition.LIKE_NEW,
            ),
            "removed": _add(
                session,
                refs,
                item_no="LF2026052800001",
                item_type=ItemType.LOST,
                title="丢失充电宝",
                description="已删除的信息不应出现在检索结果中。",
                location="图书馆",
                campus_id=refs["campus"],
                category_id=refs["cat_lost"],
                status=ItemStatus.PUBLISHED,
                published_days_ago=4,
                expire_days=6,
                deleted=True,
            ),
        }
        session.commit()
        return {**refs, **{name: item.id for name, item in items.items()}}


def _search(client: TestClient, **params: object) -> dict[str, object]:
    response = client.get("/api/v1/search/items", params=params)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["code"] == 0
    return body["data"]


def _ids(data: dict[str, object]) -> list[int]:
    return [item["id"] for item in data["items"]]


def test_default_only_viewable_sorted_by_published(
    client: TestClient, dataset: dict[str, int]
) -> None:
    data = _search(client)
    assert data["total"] == 5
    # 默认按发布时间倒序：草稿 / 待审核 / 已关闭 / 已删除都不出现
    assert _ids(data) == [dataset["headset"], dataset["keyboard"], dataset["lamp"], dataset["card"], dataset["monitor"]]
    assert data["page"] == 1 and data["page_size"] == 20
    assert data["sort"] == "latest"
    assert {item["status"] for item in data["items"]} <= {"PUBLISHED", "ON_SALE", "SOLD"}


def test_keyword_matches_title_description_and_location(client: TestClient, dataset: dict[str, int]) -> None:
    assert _ids(_search(client, q="耳机")) == [dataset["headset"]]
    assert _ids(_search(client, q="王同学")) == [dataset["card"]]
    assert _ids(_search(client, q="图书馆")) == [dataset["headset"]]
    assert _ids(_search(client, q="显示器")) == [dataset["monitor"]]
    assert _search(client, q="   ")["total"] == 5
    # 超长关键词截断后不报错
    assert client.get("/api/v1/search/items", params={"q": "耳" * 120}).status_code == 200


def test_keyword_wildcards_are_escaped(client: TestClient, dataset: dict[str, int]) -> None:
    assert _search(client, q="%")["total"] == 0
    assert _search(client, q="_")["total"] == 0


def test_combined_filters(client: TestClient, dataset: dict[str, int]) -> None:
    assert _ids(_search(client, type="SALE")) == [dataset["keyboard"], dataset["lamp"], dataset["monitor"]]
    assert _ids(_search(client, type="LOST,FOUND")) == [dataset["headset"], dataset["card"]]
    assert _ids(_search(client, campus_id=2)) == [dataset["lamp"], dataset["card"]]
    assert _ids(_search(client, category_id=dataset["cat_trade"])) == [
        dataset["keyboard"],
        dataset["lamp"],
        dataset["monitor"],
    ]
    assert _ids(_search(client, condition="USED")) == [dataset["lamp"], dataset["monitor"]]
    # AC-03-02：电子设备 + 东校区 + 近 7 天 三条件同时生效
    data = _search(
        client,
        category_id=dataset["cat_trade"],
        campus_id=2,
        time_range="7d",
    )
    assert _ids(data) == [dataset["lamp"]]
    assert data["total"] == 1


def test_time_range(client: TestClient, dataset: dict[str, int]) -> None:
    assert _ids(_search(client, time_range="3d")) == [dataset["headset"], dataset["keyboard"]]
    assert _search(client, time_range="30d")["total"] == 5


def test_custom_time_range(client: TestClient, dataset: dict[str, int]) -> None:
    start = (NOW - timedelta(days=4)).isoformat()
    end = (NOW - timedelta(hours=1)).isoformat()
    assert _ids(_search(client, time_range="custom", time_from=start, time_to=end)) == [
        dataset["headset"],
        dataset["keyboard"],
        dataset["lamp"],
    ]


def test_price_range_filters_and_swaps(client: TestClient, dataset: dict[str, int]) -> None:
    assert _ids(_search(client, price_min="100", price_max="200")) == [dataset["keyboard"]]
    # FR-03-02：下限大于上限自动交换（100—300 命中键盘与显示器）
    assert _ids(_search(client, price_min="300", price_max="100")) == [dataset["keyboard"], dataset["monitor"]]


def test_sort_price(client: TestClient, dataset: dict[str, int]) -> None:
    ascending = _ids(_search(client, sort="price_asc"))
    assert ascending[:3] == [dataset["lamp"], dataset["keyboard"], dataset["monitor"]]
    descending = _ids(_search(client, sort="price_desc"))
    assert descending[:3] == [dataset["monitor"], dataset["keyboard"], dataset["lamp"]]


def test_sort_expiring(client: TestClient, dataset: dict[str, int]) -> None:
    assert _ids(_search(client, sort="expiring"))[:3] == [
        dataset["card"],
        dataset["monitor"],
        dataset["headset"],
    ]


def test_price_sort_falls_back_for_lost(client: TestClient, dataset: dict[str, int]) -> None:
    # FR-03-03：排序对当前类型无意义时静默回退，不返回错误
    data = _search(client, type="LOST,FOUND", sort="price_asc")
    assert data["sort"] == "latest"
    assert _ids(data) == [dataset["headset"], dataset["card"]]


def test_status_filter(client: TestClient, dataset: dict[str, int]) -> None:
    assert _ids(_search(client, status="SOLD")) == [dataset["monitor"]]
    assert _ids(_search(client, status="PUBLISHED,ON_SALE")) == [
        dataset["headset"],
        dataset["keyboard"],
        dataset["lamp"],
        dataset["card"],
    ]


def test_pagination(client: TestClient, dataset: dict[str, int]) -> None:
    first = _search(client, page=1, page_size=2)
    second = _search(client, page=3, page_size=2)
    assert first["total"] == 5 and len(first["items"]) == 2
    assert len(second["items"]) == 1
    assert set(_ids(first)) & set(_ids(second)) == set()


def test_facets_counts(client: TestClient, dataset: dict[str, int]) -> None:
    data = _search(client)
    facets = data["facets"]
    assert {row["value"]: row["count"] for row in facets["type"]} == {"LOST": 1, "FOUND": 1, "SALE": 3}
    assert {row["name"]: row["count"] for row in facets["category"]} == {"校园卡": 2, "数码电子": 3}
    assert {row["name"]: row["count"] for row in facets["campus"]} == {"主校区": 3, "东校区": 2}
    assert {row["value"]: row["count"] for row in facets["status"]} == {"PUBLISHED": 2, "ON_SALE": 2, "SOLD": 1}
    assert {row["value"]: row["count"] for row in facets["condition"]} == {"LIKE_NEW": 1, "USED": 2}

    # 校区筛选不改变校区维度的计数（排除自身维度）
    filtered = _search(client, campus_id=1)
    assert {row["name"]: row["count"] for row in filtered["facets"]["campus"]} == {"主校区": 3, "东校区": 2}
    assert {row["value"]: row["count"] for row in filtered["facets"]["type"]} == {"LOST": 1, "SALE": 2}


def test_invalid_params_return_40001(client: TestClient, dataset: dict[str, int]) -> None:
    cases = [
        {"sort": "hot"},
        {"type": "UNKNOWN"},
        {"condition": "BROKEN"},
        {"status": "DRAFT"},
        {"category_id": "abc"},
        {"time_range": "custom"},
        {"time_range": "2w"},
        {"price_min": "100000"},
        {"price_min": "1.234"},
        {"time_range": "custom", "time_from": "2026-01-10T00:00:00Z", "time_to": "2024-01-01T00:00:00Z"},
        {
            "time_range": "custom",
            "time_from": "2024-01-01T00:00:00Z",
            "time_to": "2026-01-01T00:00:00Z",
        },
    ]
    for params in cases:
        response = client.get("/api/v1/search/items", params=params)
        assert response.status_code == 400, params
        assert response.json()["code"] == 40001, params


def test_page_size_limit(client: TestClient, dataset: dict[str, int]) -> None:
    response = client.get("/api/v1/search/items", params={"page_size": 101})
    assert response.status_code == 422
    assert response.json()["code"] == 42201
