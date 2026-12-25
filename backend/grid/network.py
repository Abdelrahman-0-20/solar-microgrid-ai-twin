from pydantic import BaseModel
import pandapower as pp


class GridConfig(BaseModel):
    vn_kv: float = 1.0
    pv_capacity_kw: float = 100.0
    battery_capacity_kwh: float = 200.0
    battery_power_kw: float = 50.0
    base_load_kw: float = 60.0
    seed: int = 42


def build_network(config: GridConfig):
    net = pp.create_empty_network()
    b_slack = pp.create_bus(net, vn_kv=config.vn_kv, name="slack")
    b_pv = pp.create_bus(net, vn_kv=config.vn_kv, name="pv")
    b_batt = pp.create_bus(net, vn_kv=config.vn_kv, name="battery")
    b_load = pp.create_bus(net, vn_kv=config.vn_kv, name="load")
    pp.create_ext_grid(net, b_slack, vm_pu=1.0, va_degree=0.0, s_mva=100.0, name="ext_grid")
    pp.create_line(net, b_slack, b_pv, length_km=0.1, std_type="NAYY 4x50 SE", name="line_slack_pv")
    pp.create_line(net, b_slack, b_batt, length_km=0.1, std_type="NAYY 4x50 SE", name="line_slack_batt")
    pp.create_line(net, b_slack, b_load, length_km=0.1, std_type="NAYY 4x50 SE", name="line_slack_load")
    # PV generator (index 0)
    pp.create_sgen(net, b_pv, p_mw=0.0, name="pv_gen")
    # Battery generator, idle until engine dispatches (index 1)
    pp.create_sgen(net, b_batt, p_mw=0.0, name="battery_storage")
    # Aggregate load (index 0)
    pp.create_load(net, b_load, p_mw=0.0, q_mvar=0.0, name="aggregate_load")
    return net
