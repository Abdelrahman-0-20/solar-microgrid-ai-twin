from fastapi.testclient import TestClient

from backend.ai.forecaster import Forecaster, persistence_mae
from backend.api.app import create_app
from backend.engine.engine import TimestepState
from backend.grid.network import GridConfig
from backend.grid.profiles import load_demand_kw, solar_output_kw


def _history(days: int = 14, dt: float = 900.0, seed: int = 42):
    config = GridConfig(seed=seed)
    steps = int(days * 86400 / dt)
    hist = []
    for i in range(steps):
        t = float(i * dt)
        hist.append(
            TimestepState(
                t_s=t,
                pv_kw=solar_output_kw(t, config.pv_capacity_kw, seed),
                load_kw=load_demand_kw(t, config.base_load_kw, seed),
                battery_kw=0.0,
                soc_pct=50.0,
                voltages_pu={},
                line_loading_pct={},
                losses_kw=0.0,
                solver_status="converged",
            )
        )
    return hist, config


def test_forecaster_beats_persistence_on_holdout():
    hist, config = _history()
    split = int(0.8 * len(hist))
    train, test = hist[:split], hist[split:]
    model = Forecaster(seed=42)
    model.fit(train)
    fc = model.predict(train)
    assert fc.horizon_steps == 12
    assert len(fc.pv_kw) == 12 and len(fc.load_kw) == 12
    assert fc.trained_on_steps == len(train)
    # Honest holdout: forecast the next 12 steps of the test window.
    truth_pv = [s.pv_kw for s in test[:12]]
    truth_load = [s.load_kw for s in test[:12]]
    mae_pv = sum(abs(a - b) for a, b in zip(fc.pv_kw, truth_pv)) / 12
    mae_load = sum(abs(a - b) for a, b in zip(fc.load_kw, truth_load)) / 12
    base_pv, base_load = persistence_mae(train, test[:12])
    assert mae_pv <= 0.8 * base_pv, f"PV: {mae_pv:.3f} vs baseline {base_pv:.3f}"
    assert mae_load <= 0.8 * base_load, f"load: {mae_load:.3f} vs baseline {base_load:.3f}"
    # Calendar-only determinism: same seed -> identical forecast.
    model2 = Forecaster(seed=42)
    model2.fit(train)
    assert model2.predict(train).pv_kw == fc.pv_kw


def test_forecast_endpoint_after_history():
    client = TestClient(create_app())
    for _ in range(120):
        assert client.post("/simulate/step").status_code == 200
    r = client.get("/forecast")
    assert r.status_code == 200
    body = r.json()
    assert body["horizon_steps"] == 12
    assert len(body["pv_kw"]) == 12
    assert len(body["load_kw"]) == 12
