from typing import Dict

import pandapower as pp
from pydantic import BaseModel

from backend.grid.network import GridConfig
from backend.grid.profiles import load_demand_kw, solar_output_kw

SOC_INITIAL_PCT = 50.0
ROUNDTRIP_EFFICIENCY = 0.9


class TimestepState(BaseModel):
    t_s: float
    pv_kw: float
    load_kw: float
    battery_kw: float  # positive = charging
    soc_pct: float
    voltages_pu: Dict[str, float]
    line_loading_pct: Dict[str, float]
    losses_kw: float
    solver_status: str  # "converged" | "failed"


class SimulationEngine:
    def __init__(self, net, config: GridConfig):
        self.net = net
        self.config = config
        self.t_s = 0.0
        self.soc_pct = SOC_INITIAL_PCT
        self.dispatch_kw = 0.0  # positive = charging

    def step(self, dt: float = 1.0) -> TimestepState:
        self.t_s += dt
        dt_h = dt / 3600.0
        pv_kw = solar_output_kw(self.t_s, self.config.pv_capacity_kw, self.config.seed)
        load_kw = load_demand_kw(self.t_s, self.config.base_load_kw, self.config.seed)
        # Clamp dispatch to battery power rating.
        limit = self.config.battery_power_kw
        self.dispatch_kw = max(-limit, min(limit, self.dispatch_kw))
        # Apply to pandapower net: PV injects (+), load consumes, battery charging consumes (-).
        self.net.sgen.loc[0, "p_mw"] = pv_kw / 1000.0
        self.net.load.loc[0, "p_mw"] = load_kw / 1000.0
        self.net.sgen.loc[1, "p_mw"] = -self.dispatch_kw / 1000.0
        # SOC integration.
        energy_kwh = self.dispatch_kw * dt_h
        if energy_kwh >= 0:
            self.soc_pct += (energy_kwh / self.config.battery_capacity_kwh) * 100.0 * ROUNDTRIP_EFFICIENCY
        else:
            self.soc_pct -= (-energy_kwh / self.config.battery_capacity_kwh) * 100.0 * ROUNDTRIP_EFFICIENCY
        self.soc_pct = max(0.0, min(100.0, self.soc_pct))
        # Solve.
        try:
            pp.runpp(self.net, numba=False)
            converged = bool(getattr(self.net, "converged", True))
        except Exception:
            converged = False
        if not converged:
            return TimestepState(
                t_s=self.t_s,
                pv_kw=pv_kw,
                load_kw=load_kw,
                battery_kw=self.dispatch_kw,
                soc_pct=self.soc_pct,
                voltages_pu={},
                line_loading_pct={},
                losses_kw=0.0,
                solver_status="failed",
            )
        loads = self.net.res_line["loading_percent"].astype(float) if not self.net.res_line.empty else []
        line_names = self.net.line["name"].astype(str).tolist()
        losses = float(self.net.res_line["pl_mw"].astype(float).sum()) if not self.net.res_line.empty else 0.0
        bus_names = self.net.bus["name"].astype(str).tolist()
        return TimestepState(
            t_s=self.t_s,
            pv_kw=pv_kw,
            load_kw=load_kw,
            battery_kw=self.dispatch_kw,
            soc_pct=self.soc_pct,
            voltages_pu={n: float(v) for n, v in zip(bus_names, self.net.res_bus["vm_pu"].astype(float))},
            line_loading_pct={n: float(v) for n, v in zip(line_names, loads)},
            losses_kw=losses,
            solver_status="converged",
        )
