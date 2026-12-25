from backend.engine.engine import SimulationEngine
from backend.engine.invariants import check_invariants
from backend.grid.network import GridConfig, build_network


def _engine(**kw):
    config = GridConfig(**kw)
    return SimulationEngine(build_network(config), config), config


def test_soc_rises_under_charge_falls_under_discharge():
    engine, _ = _engine()
    engine.dispatch_kw = 25.0  # charging
    start = engine.soc_pct
    for _ in range(10):
        s = engine.step(dt=60.0)
    assert s.soc_pct > start
    mid = s.soc_pct
    engine.dispatch_kw = -25.0  # discharging
    for _ in range(10):
        s = engine.step(dt=60.0)
    assert s.soc_pct < mid


def test_soc_clamped_and_dispatch_limited():
    engine, config = _engine()
    engine.dispatch_kw = 500.0  # above battery_power_kw=50
    soc = engine.soc_pct
    for _ in range(500):
        s = engine.step(dt=60.0)
        soc = s.soc_pct
        assert 0.0 <= soc <= 100.0
    assert soc == 100.0
    assert abs(s.battery_kw) <= config.battery_power_kw


def test_non_convergence_flagged_not_raised():
    engine, _ = _engine()
    engine.net.ext_grid["in_service"] = False
    s = engine.step(dt=60.0)  # must not raise
    assert s.solver_status == "failed"
    assert s.voltages_pu == {}


def test_invariants_flag_violations():
    engine, _ = _engine()
    s = engine.step(dt=60.0)
    assert check_invariants(s, expected_soc_pct=s.soc_pct) == []
    violations = check_invariants(s, expected_soc_pct=s.soc_pct + 40.0)
    assert "soc_mismatch" in violations
    bad = s.model_copy(update={"soc_pct": 150.0, "solver_status": "failed"})
    violations = check_invariants(bad, expected_soc_pct=50.0)
    assert "soc_out_of_range" in violations
    assert "solver_failed" in violations


def test_deterministic_runs():
    e1, _ = _engine()
    e2, _ = _engine()
    for _ in range(5):
        s1 = e1.step(dt=60.0)
        s2 = e2.step(dt=60.0)
    assert s1.t_s == s2.t_s
    assert s1.soc_pct == s2.soc_pct
    assert s1.voltages_pu == s2.voltages_pu
    assert s1.losses_kw == s2.losses_kw
