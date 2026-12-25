# BESS Optimizer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add load/solar forecasting and a cost/peak-minimizing charge-discharge optimizer to the microgrid digital twin, executed on the existing simulation engine and visualized on the Magic UI dashboard.

**Architecture:** New `backend/bess/` package: tariff/economics models, seeded forecasters, an LP optimizer (rolling-horizon re-plan), baselines, and a dispatch controller that drives the existing `SimulationEngine`. FastAPI exposes forecast/plan/savings; the Next.js dashboard renders a BESS panel.

**Tech Stack:** Python 3.11/3.12 (existing venv), pydantic, scipy (HiGHS LP solver — chosen, pure wheel, no commercial license), pytest; Next.js, Tailwind CSS, shadcn, Magic UI (existing `flickering-grid` ambient + `blur-fade` panels; BESS adds no new ambient effect).

**Spec:** `docs/superpowers/specs/2026-12-25-bess-optimizer-design.md` (this plan implements that spec; read both).

## Global Constraints

- Python pinned to 3.11 or 3.12 via `.python-version` + venv (same as twin); solver must install as a wheel — `scipy` HiGHS; do NOT add `pulp`/commercial solvers without re-approval.
- All backend tests run with `pytest` from repo root and must pass before commit.
- Frontend must pass `npm run build` with no TypeScript errors before commit.
- Deterministic: seeded RNG only; identical inputs produce identical forecasts and plans.
- `solver_status` is never swallowed: infeasible LP -> `fallback` dispatch + reason, never a clipped plan; engine invariants remain the final check.
- LP planning resolution is 15 min (96 steps / 24 h); engine steps execute the plan at engine `dt` (upsampled/downs hold).
- Magic UI budget unchanged: 1 ambient background + at most 2 interactive effects total; BESS panel uses plain SVG charts + `blur-fade` panels.
- Commits are per-task: `git add <task files> && git commit -m "<task>: <deliverable>"`.

## Review Focus

1. **Infeasible LP from conflicting constraints** (aggressive peak weight + tiny battery) — expectation: `DispatchPlan.solver_status="infeasible"`, `fallback` set, engine keeps running on safe dispatch. (Task 3)
2. **Forecast divergence draining the battery early** — expectation: controller re-plans within 1 step of tolerance breach; SOC never violates bounds in engine. (Task 4)
3. **Re-plan oscillation** (dispatch flip-flopping each step) — expectation: hysteresis; over a 24 h run the dispatch signal changes direction only at genuine price/profile boundaries. (Task 4)
4. **Demand-charge gaming** (optimizer spikes import in one step to game a naive peak term) — expectation: peak term uses sliding monthly-max window, not instantaneous step; test sets a 1-step spike trap. (Task 3)
5. **Savings report mismatch vs. engine-accumulated cost** — expectation: report totals match engine-integrated totals within 1% on the E2E run. (Task 6)

---

### Task 1: Solver de-risk + tariff/economics models

**Files:**
- Create: `backend/bess/__init__.py`, `backend/bess/tariff.py`, `backend/tests/test_bess_tariff.py`
- Modify: `pyproject.toml` (add `scipy`)

**Interfaces:**
- Consumes: Task-plan venv (existing twin Task 1).
- Produces: `Tariff` pydantic model (`price_per_kwh: list[float]` length 24, `demand_charge_usd_per_kw: float`, `feedin_per_kwh: float`, `currency: str = "USD"`); `BatteryParams` (`capacity_kwh`, `max_charge_kw`, `max_discharge_kw`, `min_soc_pct`, `max_soc_pct`, `charge_eff`, `discharge_eff`, `degradation_usd_per_kwh`); `ObjectiveWeights` (`energy_cost_w=1.0`, `peak_w=1.0`, `degradation_w=1.0`); `bill_kwh(price: float, kwh: float) -> float`, `demand_bill(peak_kw: float, rate: float) -> float`, `day_bill(tariff, grid_kw: list[float], step_h: float) -> dict` returning `{energy_cost, demand_cost, total}`.

- [ ] **Step 1: Write the failing test**
  In `backend/tests/test_bess_tariff.py`: (a) solver de-risk: `scipy.optimize.linprog` solves `minimize -x s.t. x <= 2` returning `x == 2`; (b) `day_bill` on a hand-computed case: 24 steps of 1 kW at price 0.20 -> energy_cost == 4.80, peak 1.0 kW at demand rate 12 -> demand_cost == 12.0, total == 16.80; (c) model validation: `Tariff` rejects price list of length != 24.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_bess_tariff.py -v`
  Expected: FAIL — `scipy` missing / `tariff` module not defined.
- [ ] **Step 3: Implement tariff models**
  Add `scipy` to `pyproject.toml` and install. `tariff.py`: pydantic models with `Field(min_length=24, max_length=24)` on prices; `day_bill` computes energy = sum(grid_kw * step_h * hourly_price), demand = peak(grid_kw) * rate, total = sum. Keep pure functions, no globals.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_bess_tariff.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add backend/bess backend/tests/test_bess_tariff.py pyproject.toml && git commit -m "feat: BESS tariff and economics models"`

---

### Task 2: Solar + load forecasters with bands

**Files:**
- Create: `backend/bess/forecast.py`, `backend/tests/test_bess_forecast.py`

**Interfaces:**
- Consumes: `Tariff`/`BatteryParams` not needed; consumes profile helpers from twin `grid/profiles.py` (`solar_output_kw`, `load_demand_kw`) for consistency.
- Produces: `Forecast` pydantic model (`t0_s: float`, `step_s: float = 900.0`, `load_kw`, `solar_kw`, `load_p10`, `load_p90`, `solar_p10`, `solar_p90`, `method: str`, `horizon_steps: int`); `forecast_solar(t0_s, horizon_steps, step_s, capacity_kw, seed, weather_factor: float = 1.0) -> Forecast-solar-fields`; `forecast_load(t0_s, horizon_steps, step_s, base_kw, seed) -> Forecast-load-fields`; `build_forecast(...) -> Forecast` combining both; `persistence_forecast(history_kw: list[float], horizon_steps: int) -> list[float]`.

- [ ] **Step 1: Write the failing test**
  In `backend/tests/test_bess_forecast.py`: (a) determinism: same seed -> identical arrays, different seed -> different cloud noise; (b) bands: for every step `p10 <= point <= p90` on both series; (c) physics: solar == 0 for t in [0, 5h) and [19h, 24h), solar peak within [33%, 67%] of day; (d) `persistence_forecast([1,2,3], 3) == [3,3,3]`; (e) `weather_factor=0.5` halves solar point estimates vs. `1.0`.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_bess_forecast.py -v`
  Expected: FAIL — `forecast` module not defined.
- [ ] **Step 3: Implement forecasters**
  `forecast.py`: solar = bell curve peaking at solar noon using twin profile shape, scaled by `capacity_kw * weather_factor`, cloud noise from seeded RNG (band width ∝ noise amplitude); load = twin double-peak profile scaled by `base_kw` (band ∝ profile variance). Persistence fallback carries last value. All pure/deterministic; bands derived analytically from noise std, not sampling.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_bess_forecast.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add backend/bess/forecast.py backend/tests/test_bess_forecast.py && git commit -m "feat: BESS solar and load forecasters"`

---

### Task 3: LP optimizer + baselines

**Files:**
- Create: `backend/bess/models.py`, `backend/bess/optimizer.py`, `backend/bess/baselines.py`, `backend/tests/test_bess_optimizer.py`

**Interfaces:**
- Consumes: `Forecast` (Task 2), `Tariff`/`BatteryParams`/`ObjectiveWeights` (Task 1), `scipy.optimize.linprog`.
- Produces: in `models.py`: `DispatchPlan` (`t0_s`, `step_s`, `charge_kw`, `discharge_kw`, `soc_pct`, `grid_kw`, `solver_status: str`, `objective_value: float`, `fallback: str | None`), `SavingsReport` (`optimized_cost`, `no_battery_cost`, `naive_cost`, `optimized_peak_kw`, `baseline_peak_kw`, `peak_reduction_pct`, `cost_saving_pct`, `currency`); `optimize_dispatch(forecast, tariff, battery, grid_import_bound_kw, weights, initial_soc_pct) -> DispatchPlan`; `no_battery_import_kw(load_kw, solar_kw) -> list[float]`; `naive_rule_dispatch(forecast, tariff, battery, thresholds) -> DispatchPlan`; `compute_savings(optimized, no_battery, naive, tariff, step_h) -> SavingsReport`.

LP formulation (fixed): variables per step: grid import `g`, charge `c`, discharge `d`, SOC `s`. Power balance: `g + solar + d = load + c` (feed-in at `feedin_per_kwh` when negative). SOC: `s[t+1] = s[t] + (c*charge_eff - d/discharge_eff)*step_h/capacity*100`. Bounds: `g <= grid_import_bound_kw`, `0 <= c <= max_charge_kw`, `0 <= d <= max_discharge_kw`, `min_soc_pct <= s <= max_soc_pct`. Objective: `energy_cost_w * (sum g*step_h*price - feedin) + degradation_w * degradation_usd_per_kwh * sum(c+d)*step_h + peak_w * demand_charge_usd_per_kw * peak_grid_kw` via auxiliary `peak` variable `>= g[t]` for all t (monthly-max semantics — pins Review Focus #4).

- [ ] **Step 1: Write the failing test**
  In `backend/tests/test_bess_optimizer.py` using design §8 scenario (off-peak 0.10 for 00–16 h, 0.35 for 17–21 h, demand 12 $/kW; battery 20 kWh/5 kW; flat load 3 kW; solar peak 4 kW noon): (a) `solver_status == "optimal"`; (b) SOC within [20, 80] for all steps; (c) >= 70% of discharge energy occurs in 17–21 h window; (d) peak grid import < no-battery peak; (e) infeasible case (battery capacity 0.001 kWh, `max_soc_pct=min_soc_pct`, forced charge requirement impossible via `grid_import_bound_kw=0` with load > 0): returns `solver_status == "infeasible"`, `fallback` non-empty, arrays still length 96; (f) baselines: `no_battery_import_kw` matches hand calc on 3-step case; naive rule charges only in low-price window.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_bess_optimizer.py -v`
  Expected: FAIL — optimizer/baselines/models not defined.
- [ ] **Step 3: Implement optimizer**
  `models.py`: pydantic models above. `optimizer.py`: build LP with `scipy.optimize.linprog` (HiGHS, `method="highs"`), variables `[g, c, d, s, peak]`, sparse constraint matrices; map results to `DispatchPlan` (SOC in %, kW arrays). On infeasibility/exception: return fallback plan holding initial SOC (all-zero dispatch, grid = net load) with reason. `baselines.py`: no-battery import = `max(load - solar, 0)`; naive rule: charge at max rate when price <= `price_low` (param), discharge when price >= `price_high`; `compute_savings` via `day_bill` for each plan.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_bess_optimizer.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add backend/bess/models.py backend/bess/optimizer.py backend/bess/baselines.py backend/tests/test_bess_optimizer.py && git commit -m "feat: BESS LP optimizer and baselines"`

---

### Task 4: Dispatch controller on the simulation engine

**Files:**
- Create: `backend/bess/controller.py`, `backend/tests/test_bess_controller.py`

**Interfaces:**
- Consumes: `DispatchPlan`, `optimize_dispatch`, `Forecast`/`build_forecast` (Tasks 2–3); twin `SimulationEngine` + `check_invariants` + `TimestepState` (engine Phase 2).
- Produces: `class DispatchController(engine, forecast_fn, optimizer_fn, config)` with `plan(t0_s) -> DispatchPlan`, `step() -> TimestepState` (applies current plan slot to engine battery dispatch), `replan_reason() -> str | None`; `PlanStep` record (`t_s`, `planned_charge_kw`, `planned_discharge_kw`, `executed_kw`, `replanned: bool`); config: `deviation_tol_pct: float = 15.0` (re-plan trigger), `hysteresis_steps: int = 4` (min steps between re-plans).

- [ ] **Step 1: Write the failing test**
  In `backend/tests/test_bess_controller.py` (engine with fixed seed): (a) 24 h execution (scaled dt for test speed): SOC stays within `BatteryParams` bounds every step and engine invariants never fire on the optimized plan; (b) deviation: inject a +40% load spike vs. forecast -> `replan_reason()` non-None on next step and a new plan is computed; (c) stability: over the nominal 24 h run, dispatch direction flips <= 6 times (pins Review Focus #3); (d) `PlanStep` records match engine-executed kW each step.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_bess_controller.py -v`
  Expected: FAIL — controller not defined.
- [ ] **Step 3: Implement controller**
  `controller.py`: hold active plan + executed index; each `step()`: map engine sim-time to plan slot, set engine battery dispatch, record `PlanStep`; check deviation `|actual - forecast| / forecast > deviation_tol_pct` (with hysteresis: suppress re-plan within `hysteresis_steps` of the last one unless invariant fires); re-plan via `build_forecast` + `optimize_dispatch` from current engine SOC. Never bypass engine invariants.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_bess_controller.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add backend/bess/controller.py backend/tests/test_bess_controller.py && git commit -m "feat: BESS dispatch controller on engine"`

---

### Task 5: API endpoints + schemas

**Files:**
- Create: `backend/tests/test_bess_api.py`
- Modify: `backend/api/schemas.py`, `backend/api/app.py`

**Interfaces:**
- Consumes: `Forecast`, `DispatchPlan`, `SavingsReport`, `DispatchController` (Tasks 2–4); existing FastAPI app + `WS /ws` (twin Phase 5).
- Produces: `GET /forecast ?horizon_steps=96` -> `Forecast` JSON; `POST /optimize` -> `DispatchPlan` (re-plans from current engine state); `GET /schedule` -> `DispatchPlan`; `GET /savings` -> `SavingsReport`; WS `/ws` also broadcasts `DispatchPlan` updates as `plan` message type.

- [ ] **Step 1: Write the failing test**
  In `backend/tests/test_bess_api.py` (ASGI `TestClient`): (a) `GET /forecast` returns 96-step arrays with `p10 <= point <= p90`; (b) `POST /optimize` returns a plan whose `grid_kw` matches `GET /schedule`; (c) `GET /savings` returns costs with `optimized_cost <= no_battery_cost`; (d) WS receives a `plan` message after `POST /optimize`.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_bess_api.py -v`
  Expected: FAIL — routes not defined.
- [ ] **Step 3: Implement API**
  `schemas.py`: mirror `Forecast`/`DispatchPlan`/`SavingsReport` as response models. `app.py`: hold a lazy `DispatchController` in app state (built from engine + default scenario params); endpoints call controller/forecast functions; WS fan-out includes plan messages; keep endpoints idempotent and read-safe where possible.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_bess_api.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add backend/api backend/tests/test_bess_api.py && git commit -m "feat: BESS forecast/optimize/schedule/savings API"`

---

### Task 6: BESS dashboard panel (Magic UI)

**Files:**
- Create: `frontend/components/bess-panel.tsx`, `frontend/components/forecast-chart.tsx`, `frontend/components/dispatch-strip.tsx`, `frontend/lib/bess-api.ts`
- Modify: `frontend/app/page.tsx`

**Interfaces:**
- Consumes: `GET /forecast|/schedule|/savings` + WS `plan` messages (Task 5); v1 design §7.
- Produces: BESS panel rendering forecast-vs-actual chart, dispatch/SOC strip, savings + peak-reduction badges, Run-optimizer control; `lib/bess-api.ts` typed client (`getForecast`, `getSchedule`, `getSavings`, `runOptimizer`).

- [ ] **Step 1: Write the failing check**
  Build gate: add `frontend/lib/bess-api.ts` types mirroring `DispatchPlan`/`SavingsReport`; assert `npm run build` FAILS before `bess-panel.tsx` exists (import error expected and recorded).
- [ ] **Step 2: Scaffold panel (no new Magic UI ambient)**
  Reuse existing `flickering-grid` background; wrap panel in `blur-fade`. Components: `forecast-chart.tsx` (lightweight SVG: load+solar point lines, P10–P90 band paths, actual overlay), `dispatch-strip.tsx` (charge/discharge bars + SOC line + peak-window shading), `bess-panel.tsx` (badges + Run-optimizer button + weights sliders). `lib/bess-api.ts` with fetch + WS types.
- [ ] **Step 3: Wire into page**
  Add `<BessPanel />` to `frontend/app/page.tsx` below existing panels; poll `/savings` every 5 s, WS `plan` messages update chart data; include `<figcaption>`/text summary of chart for screen readers; verify keyboard focus order and mobile layout.
- [ ] **Step 4: Run build to verify it passes**
  Run: `npm run build` (and `tsc --noEmit`)
  Expected: PASS, no TS errors.
- [ ] **Step 5: Commit**
  `git add frontend && git commit -m "feat: BESS dashboard panel with forecast and savings"`

---

### Task 7: End-to-end savings validation + docs

**Files:**
- Create: `backend/tests/test_bess_e2e.py`, `docs/bess-demo.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: full BESS pipeline (Tasks 1–6) + twin engine.
- Produces: green E2E test proving savings; demo script; README section.

- [ ] **Step 1: Write the failing test**
  `backend/tests/test_bess_e2e.py`: (a) 24 h scenario through controller: engine-accumulated energy cost (integrate actual grid import × tariff) vs. `SavingsReport.optimized_cost` within 1%; (b) `optimized_cost <= min(no_battery_cost, naive_cost)`; (c) optimized peak strictly < no-battery peak; (d) SOC bounds hold all day. Expected FAIL before hardening if wiring is incomplete.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_bess_e2e.py -v`
  Expected: FAIL (integration gaps) or PASS if pipeline already holds — record which.
- [ ] **Step 3: Harden + document**
  Fix any mismatch (step mapping, cost integration, tolerance). Write `docs/bess-demo.md` (scenario setup, run optimizer, read savings vs. baselines, force deviation to trigger re-plan) and README BESS section (solver note, how to run `pytest -k bess`).
- [ ] **Step 4: Run full suite**
  Run: `pytest -v` then `npm run build`
  Expected: PASS / clean build.
- [ ] **Step 5: Commit**
  `git add backend/tests/test_bess_e2e.py docs/bess-demo.md README.md && git commit -m "docs: BESS e2e savings validation and demo"` then `git tag v0.2.0-bess` (only if twin v0.1.0 already tagged; else note pending).
