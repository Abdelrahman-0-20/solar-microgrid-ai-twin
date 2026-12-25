from fastapi.testclient import TestClient

from backend.api.app import _ws_origin_allowed, create_app


def test_foreign_origin_rejected_by_gate():
    assert _ws_origin_allowed("https://evil.example") is False
    assert _ws_origin_allowed("http://localhost:3000") is True
    # Absent Origin = non-browser local client (curl/websocat), allowed:
    # every browser WS upgrade sends Origin, so CSWSH stays blocked.
    assert _ws_origin_allowed(None) is True


def test_local_origin_websocket_accepted():
    app = create_app()
    client = TestClient(app)
    client.post("/simulate/step")
    with client.websocket_connect("/ws", headers={"Origin": "http://localhost:3000"}) as ws:
        msg = ws.receive_json()
        assert "state" in msg


def test_concurrent_step_rejected_with_429():
    app = create_app()
    client = TestClient(app)
    with app.state.step_lock:
        r = client.post("/simulate/step")
    assert r.status_code == 429
