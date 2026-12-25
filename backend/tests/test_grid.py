import pandapower as pp
import pytest

from backend.grid.network import GridConfig, build_network
from backend.grid.profiles import load_demand_kw, solar_output_kw


def _apply_midday(net, config):
    t_noon = 12.5 * 3600  # 12:30
    pv = solar_output_kw(t_noon, config.pv_capacity_kw, config.seed)
    load = load_demand_kw(t_noon, config.base_load_kw, config.seed)
    # PV bus is sgen index 0; load bus is load index 0 (build_network order)
    net.sgen.loc[0, "p_mw"] = pv / 1000.0
    net.load.loc[0, "p_mw"] = load / 1000.0
    return pv, load


def test_network_runs_and_voltages_in_band_at_noon():
    config = GridConfig()
    net = build_network(config)
    pv, load = _apply_midday(net, config)
    assert pv > 0.5 * config.pv_capacity_kw
    pp.runpp(net, numba=False)
    assert "vm_pu" in net.res_bus
    v = net.res_bus["vm_pu"].astype(float)
    assert ((v >= 0.9) & (v <= 1.1)).all(), f"voltages out of band: {v.tolist()}"


def test_solar_zero_at_night_peak_at_noon_deterministic():
    cap = 100.0
    assert solar_output_kw(0.0, cap, 42) == 0.0
    assert solar_output_kw(23.5 * 3600, cap, 42) == 0.0
    noon = solar_output_kw(12.5 * 3600, cap, 42)
    morning = solar_output_kw(8.0 * 3600, cap, 42)
    evening = solar_output_kw(17.0 * 3600, cap, 42)
    assert noon > morning
    assert noon > evening
    assert noon <= cap
    # determinism
    assert solar_output_kw(12.5 * 3600, cap, 42) == noon
    assert solar_output_kw(9876.0, cap, 7) == solar_output_kw(9876.0, cap, 7)


def test_load_double_peak_and_deterministic():
    base = 60.0
    morning_peak = load_demand_kw(8.0 * 3600, base, 42)
    evening_peak = load_demand_kw(19.0 * 3600, base, 42)
    night = load_demand_kw(2.0 * 3600, base, 42)
    assert morning_peak > base
    assert evening_peak > base
    assert night < morning_peak
    assert night < evening_peak
    assert load_demand_kw(8.0 * 3600, base, 42) == morning_peak
    assert load_demand_kw(43210.0, base, 3) == load_demand_kw(43210.0, base, 3)
