import socket

from backend.engine.engine import SimulationEngine, TimestepState
from backend.grid.network import GridConfig, build_network
from backend.ot.client import ModbusTwinClient
from backend.ot.server import ModbusTwinServer


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _state() -> TimestepState:
    config = GridConfig()
    engine = SimulationEngine(build_network(config), config)
    engine.dispatch_kw = 25.0
    for _ in range(5):
        state = engine.step(dt=60.0)
    return state


def test_modbus_roundtrip_matches_state():
    state = _state()
    port = _free_port()
    server = ModbusTwinServer(port=port)
    server.start()
    try:
        server.update_state(state)
        client = ModbusTwinClient(port=port)
        client.connect()
        try:
            read = client.read_state()
        finally:
            client.close()
    finally:
        server.stop()
    assert abs(read["pv_kw"] - state.pv_kw) <= 0.05
    assert abs(read["soc_pct"] - state.soc_pct) <= 0.05
    assert read["solver_status"] == 0
    assert int(read["t_s"]) == int(state.t_s)
    for key in ("v_slack_pu", "v_pv_pu", "v_battery_pu", "v_load_pu"):
        assert 0.9 <= read[key] <= 1.1


def test_register_map_doc_lists_every_read_field():
    with open("docs/register-map.md", encoding="utf-8") as f:
        doc = f.read()
    for field in (
        "pv_kw",
        "battery_kw",
        "soc_pct",
        "v_slack_pu",
        "v_pv_pu",
        "v_battery_pu",
        "v_load_pu",
        "losses_kw",
        "solver_status",
        "t_s",
    ):
        assert field in doc
