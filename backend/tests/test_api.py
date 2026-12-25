from fastapi.testclient import TestClient

from backend.api.app import create_app


def test_control_flow_and_state():
    client = TestClient(create_app())
    r = client.post("/simulate/step")
    assert r.status_code == 200
    body = r.json()
    assert body["state"]["t_s"] > 0
    assert "soc_pct" in body["state"]
    assert body["running"] is False
    r = client.get("/state")
    assert r.status_code == 200
    assert r.json()["state"]["t_s"] == body["state"]["t_s"]
    assert client.get("/events").json() == []
    # idempotent start/pause
    assert client.post("/simulate/start").status_code == 200
    assert client.post("/simulate/start").status_code == 200
    assert client.post("/simulate/pause").status_code == 200
    assert client.post("/simulate/pause").status_code == 200
    assert r.json()["state"]["t_s"] == body["state"]["t_s"]


def test_attack_lifecycle_emits_events():
    client = TestClient(create_app())
    assert client.post("/attack/start", params={"attack": "mitm_spoof"}).status_code == 200
    for _ in range(4):
        assert client.post("/simulate/step").status_code == 200
    events = client.get("/events").json()
    assert any(e["attack"] == "mitm_spoof" for e in events)
    assert client.post("/attack/stop", params={"attack": "mitm_spoof"}).status_code == 200
    marker = len(events)
    client.post("/simulate/step")
    events2 = client.get("/events").json()
    assert len(events2) == marker


def test_unknown_attack_rejected():
    client = TestClient(create_app())
    assert client.post("/attack/start", params={"attack": "bogus"}).status_code == 404


def test_websocket_catchup_and_stream():
    client = TestClient(create_app())
    client.post("/simulate/step")
    with client.websocket_connect("/ws") as ws:
        msg = ws.receive_json()
        assert msg["state"]["t_s"] > 0
        client.post("/simulate/step")
        msg2 = ws.receive_json()
        assert msg2["state"]["t_s"] > msg["state"]["t_s"]
