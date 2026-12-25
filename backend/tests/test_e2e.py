from fastapi.testclient import TestClient

from backend.api.app import create_app


def test_e2e_attack_detected_and_recovers():
    client = TestClient(create_app())
    for _ in range(3):
        assert client.post("/simulate/step").status_code == 200
    assert client.get("/events").json() == []
    nominal = client.get("/state").json()["state"]
    assert nominal["solver_status"] == "converged"

    assert client.post("/attack/start", params={"attack": "mitm_spoof"}).status_code == 200
    for _ in range(4):
        assert client.post("/simulate/step").status_code == 200
    events = client.get("/events").json()
    assert any(
        e["attack"] == "mitm_spoof" and e["invariant"] == "soc_mismatch" for e in events
    )

    assert client.post("/attack/stop", params={"attack": "mitm_spoof"}).status_code == 200
    marker = len(events)
    for _ in range(3):
        assert client.post("/simulate/step").status_code == 200
    assert len(client.get("/events").json()) == marker
    assert client.get("/state").json()["state"]["solver_status"] == "converged"
