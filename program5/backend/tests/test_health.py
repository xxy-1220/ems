from fastapi.testclient import TestClient


def test_healthz_returns_envelope(client: TestClient) -> None:
    resp = client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    assert body["message"] == "ok"
    assert body["data"]["status"] == "ok"
    assert body["trace_id"]
    assert resp.headers["X-Trace-Id"] == body["trace_id"]


def test_trace_id_is_propagated(client: TestClient) -> None:
    resp = client.get("/healthz", headers={"X-Trace-Id": "trace-for-test"})
    assert resp.headers["X-Trace-Id"] == "trace-for-test"
    assert resp.json()["trace_id"] == "trace-for-test"
