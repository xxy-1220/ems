from fastapi.testclient import TestClient


def test_state_conflict_maps_to_40901(client: TestClient) -> None:
    resp = client.get("/api/v1/_probe/conflict")
    assert resp.status_code == 409
    assert resp.json()["code"] == 40901
    assert resp.json()["trace_id"]


def test_restricted_account_maps_to_40302(client: TestClient) -> None:
    resp = client.get("/api/v1/_probe/restricted")
    assert resp.status_code == 403
    assert resp.json()["code"] == 40302


def test_unknown_route_maps_to_40401(client: TestClient) -> None:
    resp = client.get("/api/v1/not-exist")
    assert resp.status_code == 404
    assert resp.json()["code"] == 40401


def test_request_validation_maps_to_42201(client: TestClient) -> None:
    resp = client.get("/api/v1/_probe/echo", params={"q": "abc"})
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == 42201
    assert body["data"][0]["field"] == "q"


def test_unhandled_error_maps_to_50000(client: TestClient) -> None:
    resp = client.get("/api/v1/_probe/boom")
    assert resp.status_code == 500
    assert resp.json()["code"] == 50000
