# BESS Optimizer — System Design

**Date:** 2026-12-25
**Status:** Draft for approval
**Owner:** lead
**Relates to:** [Microgrid Digital Twin design](2026-12-25-microgrid-digital-twin-design.md), `WORKFLOW.md` (project root)

## 1. Intent

Add a **Battery Energy Storage Optimizer** to the microgrid digital twin. For each planning horizon the optimizer **predicts load demand and solar production**, then computes a **charge/discharge dispatch schedule** that minimizes electricity cost and/or peak demand, subject to battery physics and grid constraints. The schedule executes on the existing simulation engine, so every decision is visible and verifiable in the twin's power-flow model.

**Success when demonstrated:** a viewer loads a 24 h tariff + weather/profile scenario, runs the optimizer, and sees the predicted load/solar vs. forecast-actual band, a dispatch schedule (charge cheap / discharge at peak), and a quantified saving vs. a no-battery or naive-rule baseline — all rendered on the dashboard.

## 2. Goals / Non-goals / Anti-goals

**Goals:**
- 24 h goal. Horizon: day-ahead 24 h plan plus rolling re-planning at each sim step (MPC-lite).
- Predict solar and load 24 h ahead from profiles + weather adjustment, with persistence fallback.
- Minimize a weighted objective: energy cost ($/kWh tariff) + demand charge ($/kW monthly peak) — weights configurable.
- Respect hard constraints: SOC bounds, C-rate, charge/discharge efficiency, line/voltage limits from the pandapower model.
- Report savings and peak-shaving vs. two baselines: no-battery and naive threshold rule.
- Integrate with twin: dispatch drives `SimulationEngine`; forecast/plan/savings on the API and dashboard.

**Non-goals (v1):**
- ML training pipeline (no learned model training; forecasters are statistical + weather-driven in v1).
- Multi-battery / multi-site fleet optimization; real-time hardware dispatch; market bidding (ancillary services, arbitrage across days beyond the horizon).
- Battery degradation physics beyond a linear $/kWh-throughput penalty.

**Anti-goals:**
- No "optimal" schedule that violates SOC, C-rate, or voltage/loading limits in the engine — infeasible is reported, never silently clipped.
- No forecast presented as actual: forecast, plan, and actual are three distinct, labeled series everywhere.
- No hidden solver failures: LP status, infeasibility reason, and fallback dispatch are first-class outputs.

## 3. Constraints

- Backend: Python 3.11/3.12 venv (same as twin); optimizer solver as a pure-Python dependency (no commercial solver license).
- Determinism: seeded RNG everywhere; same inputs -> same plan, bit-for-bit in tests.
- Time step: plans computed at engine `dt` (default 1 s sim-time per step; planning resolution configurable, default 15 min for the LP, aggregated to engine steps at execution).
- Frontend: Next.js + Magic UI + shadcn (same dashboard); BESS adds panels only — existing ambient background + effect budget unchanged.
- All new plan/design docs in `docs/superpowers/`; code is TDD with frequent commits.

## 4. Approaches considered

**A. Rule-based heuristic (thresholds).** Charge when price < p_low or solar surplus; discharge when price > p_high or load > peak_threshold. Tiny code, easy to explain.
*Trade-off:* no optimality guarantee; behaves badly when tariff/load shapes change; can't trade cost vs. peak demand explicitly. Fails the "minimize" requirement honestly.

**B. Linear-programming optimizer with rolling re-plan (chosen).** LP over the horizon: minimize tariff-weighted grid import + demand-charge term + degradation penalty, s.t. SOC dynamics, efficiency, C-rate, and PF-derived import bounds. Re-solve every N steps (rolling horizon / MPC-lite) so forecast updates and actual-vs-forecast divergence feed back.
*Trade-off:* needs a solver (pulp/OR-Tools/scipy) and careful constraint formulation; assumes linear efficiency (no on/off binary logic for charge vs. discharge in v1 — enforced by penalizing simultaneous charge+discharge, which LP optima naturally avoid under positive prices). Gives provable optimality for the stated linear model and clean infeasibility reporting. Fits the twin's discrete-step engine directly.

**C. Full MPC with ML forecasters + MILP (charge/discharge binaries, trained models).** Most faithful; heaviest: model-training workflow, binary variables, tuneable but expensive to make deterministic and testable. Deferred — it becomes the v2 upgrade path on top of B's interfaces (same `Forecast` / `DispatchPlan` types).

**Choice: B, with C as the upgrade path.** If v1 succeeds, forecasters gain a trained-model variant and the optimizer gains binaries without changing API/dashboard types.

## 5. System architecture

```
[ Weather / tariff / history ]
            |
            v
[ Forecaster ] --(Forecast: load + solar series + bands)--> [ Optimizer (LP) ]
                                                          ^                       |
[ Engine state (SOC, t) ] --------------------------------+                       v
[ Grid PF constraints (import bound) ] -------------------+        [ DispatchPlan: P_chg/P_dis per step ]
                                                                          |
                                                                          v
                                                [ Dispatch controller ] --> [ SimulationEngine ]
                                                                          |
[ Baselines ] --(no-battery, naive rule)-------------------->| savings report <-+
                                                                                 v
                                                        [ API: /forecast /optimize /schedule ] --> [ Dashboard ]
```

### Modules (`backend/bess/`)

1. **`bess/forecast.py` — Forecasters.** `SolarForecast`: bell-profile + cloud-noise baseline, corrected by weather (clear-sky index / irradiance factor when supplied), persistence fallback (`last value carried`). `LoadForecast`: double-peak profile + day-type factor, persistence fallback. Both pure, seeded, deterministic. Output `Forecast` with per-step point estimate + P10/P90 band.
2. **`bess/tariff.py` — Tariff & economics.** `Tariff`: hourly energy price ($/kWh), demand charge ($/kW-month on sliding-window peak), feed-in price. `BatteryEconomics`: capex amort. (report-only in v1), degradation penalty ($/kWh throughput), efficiency. All economic numbers live here, not in the solver.
3. **`bess/optimizer.py` — LP optimizer.** `optimize(forecast, tariff, battery, engine_state, grid_bound, weights) -> DispatchPlan`. Variables per step: grid import, charge, discharge, SOC. Objective: weighted energy cost + demand charge + degradation. Constraints: SOC dynamics with efficiency, SOC/C-rate bounds, no simultaneous charge+discharge (penalty + validity check), import <= grid bound from PF. Returns solver status; infeasible -> fallback (hold SOC / safe discharge) + reason, never a clipped plan.
4. **`bess/baselines.py` — Baselines.** `NoBatteryBaseline` (grid import = load - solar, clipped at 0, excess curtailed) and `NaiveRuleBaseline` (fixed price thresholds) for savings comparison.
5. **`bess/controller.py` — Dispatch controller.** Owns the active `DispatchPlan`, applies it to the engine step-by-step, triggers re-plan when (a) horizon slides, (b) |actual-forecast| exceeds tolerance, or (c) engine reports invariant violation. Emits `PlanStep` records (planned vs. executed).

### Integration points (existing twin)

- **Engine (Phase 2):** dispatch controller sets battery `sgen` from the plan; engine keeps SOC integration + invariant checks unchanged — optimizer output is *checked*, never trusted blindly.
- **API (Phase 5):** `GET /forecast`, `POST /optimize`, `GET /schedule`, `GET /savings`; plan/actual/savings pushed on `/ws`.
- **Dashboard (Phase 6):** BESS panel — forecast-vs-actual chart, dispatch schedule strip, savings/peak badges (Magic UI panels, see §7).

## 6. Data model (core types)

- `Forecast`: `t0_s`, `step_s`, `load_kw: list[float]`, `solar_kw: list[float]`, `load_p10/p90`, `solar_p10/p90`, `method: str`, `horizon_steps: int`.
- `Tariff`: `price_per_kwh: list[float]` (24 h), `demand_charge_usd_per_kw`, `feedin_per_kwh`, `currency: str`.
- `BatteryParams`: `capacity_kwh`, `max_charge_kw`, `max_discharge_kw`, `min_soc_pct`, `max_soc_pct`, `charge_eff`, `discharge_eff`, `degradation_usd_per_kwh`.
- `ObjectiveWeights`: `energy_cost_w`, `peak_w`, `degradation_w` (defaults: energy 1.0, peak 1.0 when demand charge present else 0, degradation 1.0).
- `DispatchPlan`: `t0_s`, `step_s`, `charge_kw: list`, `discharge_kw: list`, `soc_pct: list`, `grid_kw: list`, `solver_status: str`, `objective_value: float`, `fallback: str | None`.
- `SavingsReport`: `optimized_cost`, `no_battery_cost`, `naive_cost`, `optimized_peak_kw`, `baseline_peak_kw`, `peak_reduction_pct`, `cost_saving_pct`, `currency`.
- All as `pydantic` models; frontend types generated/mirrored from `api/schemas.py`.

## 7. Dashboard additions (Magic UI)

- **BESS panel (hero):** forecast vs. actual chart (load + solar, P10–P90 band) — lightweight SVG, same pattern as existing `state-chart.tsx`.
- **Dispatch strip:** charge/discharge timeline with SOC trajectory; peak window highlighted.
- **Savings badges:** cost saved % vs. no-battery, peak reduction % — `number-ticker`-style display (only if component budget allows; else plain styled text — budget rule: still 1 ambient + ≤2 interactive effects total).
- **Controls:** tariff/weather scenario picker, "Run optimizer" button (`shimmer-button` or existing `rainbow-button` pattern), weights sliders (energy vs. peak).
- Accessibility: semantic HTML, labeled controls, keyboard-reachable; chart has a text summary for screen readers.

## 8. Optimizer worked example (design check)

Scenario: 24 h, tariff 0.10 $/kWh off-peak (00–16 h), 0.35 $/kWh peak (17–21 h), demand charge 12 $/kW-month. Battery 20 kWh / 5 kW. Expected optimal shape: charge overnight + from midday solar surplus to ~80 %, discharge 17–21 h to shave the evening peak; grid import flattens; SOC never below 20 %. The plan's Task 3 test pins this shape (asserts discharge concentrated in peak window and peak import < no-battery peak).

## 9. Testing strategy

- Unit: forecaster determinism + band sanity (P10 ≤ point ≤ P90); tariff math; LP on the §8 scenario (feasible, shape assertions); baseline math on hand-computed cases; controller re-plan triggers.
- Integration: optimizer -> engine loop: SOC bounds respected over a full simulated day; invariant violations from bad plans are caught by engine detectors, not hidden.
- API: `POST /optimize` returns plan + savings; `/schedule` matches engine execution.
- Each feature lands with its failing test first (TDD, per writing-plans).

## 10. Left to the builder (plan decides)

- Solver backend choice (`pulp` with bundled CBC vs. `scipy.optimize.linprog` HiGHS) — plan picks one and pins it in `pyproject.toml`.
- LP planning resolution vs. engine step mapping (default 15 min -> engine steps).
- Forecast weather input format (CSV upload vs. inline scenario params in v1 — plan picks params-only).

## 11. Risks

- LP infeasibility from conflicting constraints (tiny battery + aggressive peak weight) -> explicit fallback + reason; test pins it.
- Forecast divergence exhausting battery early -> re-plan trigger on deviation tolerance; test pins re-plan behavior.
- Solver dependency friction (native wheels on pinned Python) -> de-risk in plan Task 1 alongside pandapower; fallback to scipy if pulp fails.
- Peak-chasing oscillation (re-plan flip-flops dispatch) -> hysteresis on re-plan trigger; test pins stability over 24 h.
