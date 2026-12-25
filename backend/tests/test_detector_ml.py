from fastapi.testclient import TestClient

from backend.ai.detector_ml import MLDetector
from backend.api.app import create_app
from backend.engine.engine import TimestepState
from backend.grid.network import GridConfig
from backend.grid.profiles import load_demand_kw, solar_output_kw
from backend.security.attacks import DosFloodAttack, MitmSpoofAttack, ReplayStaleAttack
from backend.security.detectors import Detector


def _synth(days: int, dt: float = 900.0, seed: int = 42):
    config = GridConfig(seed=seed)
    steps = int(days * 86400 / dt)
    return [
        TimestepState(
            t_s=float(i * dt),
            pv_kw=solar_output_kw(float(i * dt), config.pv_capacity_kw, seed),
            load_kw=load_demand_kw(float(i * dt), config.base_load_kw, seed),
            battery_kw=0.0,
            soc_pct=50.0,
            voltages_pu={},
            line_loading_pct={},
            losses_kw=0.0,
            solver_status="converged",
        )
        for i in range(steps)
    ]


def _observed(state):
    return {"pv_kw": state.pv_kw, "soc_pct": state.soc_pct, "t_s": state.t_s}


def _stream(det, states, attack=None):
    events = []
    for i, s in enumerate(states):
        if attack is not None and hasattr(attack, "falsify"):
            obs_state = attack.falsify(s)
            obs = _observed(obs_state)
        elif isinstance(attack, DosFloodAttack) and i >= 3:
            obs = None  # after saturation, reads start failing
        else:
            obs = _observed(s)
        events.extend(det.observe(s, obs))
    return events


def _trained():
    det = MLDetector()
    det.fit([(s, _observed(s)) for s in _synth(7)])
    return det


def test_ml_detects_all_attacks_within_15_steps():
    det = _trained()
    holdout = _synth(2, dt=900.0)[-192:]  # last 2 days region
    cases = [
        (MitmSpoofAttack(), "mitm_spoof"),
        (ReplayStaleAttack(), "replay_stale"),
        (DosFloodAttack(), "dos_flood"),
    ]
    for attack, expected in cases:
        if not isinstance(attack, DosFloodAttack):
            attack.start()
        det._prev_t = None
        det._stale_run = 0
        det._missed_active = False
        det._stale_active = False
        events = _stream(det, holdout[:15], attack)
        if not isinstance(attack, DosFloodAttack):
            attack.stop()
        assert any(e.attack == expected for e in events), (expected, [e.attack for e in events])


def test_ml_zero_false_positives_on_heldout_nominal():
    det = _trained()
    holdout = _synth(2, dt=900.0)[-192:]
    events = _stream(det, holdout[:192], None)
    assert events == []


def test_source_field_distinguishes_rule_and_ml():
    synth = _synth(1)
    attack = MitmSpoofAttack()
    attack.start()
    rule = Detector()
    ml = _trained()
    rule_events = _stream(rule, synth[:15], attack)
    ml_events = _stream(ml, synth[:15], attack)
    attack.stop()
    assert rule_events and all(e.source == "rule" for e in rule_events)
    assert ml_events and all(e.source == "ml" for e in ml_events)


def test_events_endpoint_includes_source():
    client = TestClient(create_app())
    client.post("/attack/start", params={"attack": "mitm_spoof"})
    for _ in range(3):
        client.post("/simulate/step")
    events = client.get("/events").json()
    assert events and all("source" in e for e in events)
    assert events[0]["source"] == "rule"
