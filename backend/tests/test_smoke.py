import pandapower as pp
import pandapower.networks as pn


def test_pandapower_imports_and_empty_network():
    net = pp.create_empty_network()
    assert net is not None
    assert net.bus.empty
    assert net.line.empty


def test_trivial_two_bus_power_flow_converges():
    net = pp.create_empty_network()
    b1 = pp.create_bus(net, vn_kv=1.0, name="slack")
    b2 = pp.create_bus(net, vn_kv=1.0, name="load")
    pp.create_ext_grid(net, b1, vm_pu=1.0, va_degree=0.0, s_mva=100.0, name="ext_grid")
    pp.create_line(net, b1, b2, length_km=0.1, std_type="NAYY 4x50 SE", name="line_1")
    pp.create_load(net, b2, p_mw=0.05, q_mvar=0.01, name="load_1")
    pp.runpp(net, numba=False)
    assert "vm_pu" in net.res_bus
    v_load = float(net.res_bus.loc[b2, "vm_pu"])
    assert 0.9 <= v_load <= 1.1, f"load bus voltage out of band: {v_load}"
