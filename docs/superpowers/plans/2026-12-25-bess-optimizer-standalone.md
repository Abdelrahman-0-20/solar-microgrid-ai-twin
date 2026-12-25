# BESS Optimizer (Standalone) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a standalone FastAPI + Next.js (Magic UI) BESS optimizer: configure site -> ingest data -> forecast 24 h -> LP-optimize dispatch -> backtest vs. baselines -> human review -> simulated dispatch with 15-min rolling re-plan.

**Architecture:** Python owns forecast + LP (scipy/HiGHS) + simulator; FastAPI exposes REST; Next.js + Magic UI renders KPIs/schedules. Human gate at step 6 — no auto-dispatch to a real BMS in v1.

**Tech Stack:** Python 3.11/3.12 (venv), pydantic, scipy (HiGHS), pytest; FastAPI; Next.js, Tailwind CSS, shadcn, Magic UI (`animated-grid-pattern`, `blur-fade`, `bento-grid`, `shimmer-button` — ops-restrained, no heavy effects).

**Spec:** `docs/superpowers/specs/2026-12-25-bess-optimizer-standalone-design.md` (this plan implements that spec; read both). Twin-integrated alternative: `docs/superpowers/plans/2026-12-25-bess-optimizer.md` — do NOT implement both.

## Global Constraints

- Python pinned to 3.11 or 3.12 via `.python-version` + venv; scipy/HiGHS only, no commercial solvers.
- All backend tests run with `pytest` from repo root and must pass before commit.
- Frontend must pass `npm run build` with no TypeScript errors before commit.
- Deterministic: seeded RNG; same inputs -> same forecast and schedule.
- `P_peak >= historic monthly peak` in the LP; terminal SoC target; throughput degradation cost; slack variables for soft guards — hard SoC/C-rate bounds never violated.
- Dispatch is SIMULATED only in v1; step 6 human gate required before dispatch execution.
- Magic UI: header `animated-grid-pattern` + `blur-fade` + `bento-grid` + `shimmer-button` only; no globe/warp/marquee/particles; `prefers-reduced-motion` honored.
- Commits are per-task: `git add <task files> && git commit -m "<task>: <deliverable>"`.

## Review Focus

1. **NaN / missing input data** — expectation: ingest rejects or interpolates explicitly; never propagates NaN into LP or KPIs. (Task 2)
2. **Infeasible SoC path** (conflicting guards/targets) — expectation: schedule status `infeasible` with slack report, simulator never executes a violating plan. (Task 5)
3. **Historic peak gaming** — expectation: `P_peak` floor at historic monthly peak; test sets a 1-step spike trap the optimizer must not chase. (Task 5)
4. **Wasteful cycling on tiny spreads** — expectation: throughput cost suppresses cycles whose gross spread < degradation cost; test pins zero cycling on flat-price day. (Task 5)
5. **Zero-price arbitrage loop** — expectation: no infinite charge/discharge at zero price; terminal SoC + throughput cost bound the cycle count. (Task 5/6)

---

### Task 1: Repo scaffold, SiteConfig model, solver de-risk

**Files:**
- Create: `.python-version`, `pyproject.toml`, `backend/__init__.py`, `backend/models.py`, `backend/tests/__init__.py`, `backend/tests/test_scaffold.py`, `README.md`
- Modify: `.gitignore`

**Interfaces:**
- Produces for all later tasks: venv + `pytest` from root; `scipy.optimize.linprog` (HiGHS) solves a toy LP; `SiteConfig` pydantic model: `Battery(capacity_kwh=500.0, max_power_kw=250.0, min_soc_pct=20.0, max_soc_pct=90.0, charge_eff=0.95, discharge_eff=0.95, degradation_usd_per_kwh=0.02)`, `Tariff(price_per_kwh: list[24], demand_charge_usd_per_kw, feedin_per_kwh)`, `Limits(max_grid_kw, terminal_soc_pct)`; `Schedule`/`KPIs` shells defined here (fields filled by Tasks 5–6).

- [ ] **Step 1: Write the failing test**
  `test_scaffold.py`: (a) HiGHS toy LP optimum correct; (b) `SiteConfig` defaults match C3/C4 (500 kWh / 250 kW); (c) `SiteConfig` rejects 23-price tariff and `min_soc_pct >= max_soc_pct`.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_scaffold.py -v`
  Expected: FAIL — scipy missing / models not defined.
- [ ] **Step 3: Scaffold + implement models**
  `git init` on `main`; `.python-version` `3.12`; venv; install `scipy`, `pydantic`, `fastapi`, `pytest` (+ `httpx` for API tests later). `models.py`: pydantic `Battery`, `Tariff`, `Limits`, `SiteConfig`, plus `Schedule`/`KPIs` field shells. `.gitignore` (venv, `__pycache__`, `node_modules`, `.next`). `README.md` skeleton.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_scaffold.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add .python-version pyproject.toml backend .gitignore README.md && git commit -m "chore: scaffold and SiteConfig models"`

---

### Task 2: Data ingest (synthetic generator + CSV)

**Files:**
- Create: `backend/data.py`, `backend/tests/test_data.py`

**Interfaces:**
- Consumes: `SiteConfig` (Task 1).
- Produces: `load_series(n_steps, step_min=15, seed) -> Series` (load kW + solar kW + price-aligned); `ingest_csv(path, site) -> Series`; `Series` pydantic model (`load_kw`, `solar_kw`, `price_per_kwh`, `step_min`, `seed: int | None`).

- [ ] **Step 1: Write the failing test**
  `test_data.py`: (a) synthetic determinism (same seed identical, different seed differs); (b) CSV round-trip (write 96-row CSV, ingest, arrays equal inputs); (c) NaN/missing rows: malformed CSV raises a named error (Review Focus #1), never returns NaN arrays.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_data.py -v`
  Expected: FAIL — data module not defined.
- [ ] **Step 3: Implement ingest**
  `data.py`: seeded synthetic generator (double-peak load, bell solar); CSV reader with explicit schema validation (reject NaN/negative/non-monotonic time with a clear error). Pure functions, deterministic.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_data.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add backend/data.py backend/tests/test_data.py && git commit -m "feat: data ingest synthetic and CSV"`

---

### Task 3: Load forecaster (baseline statistical)

**Files:**
- Create: `backend/forecast_load.py`, `backend/tests/test_forecast_load.py`

**Interfaces:**
- Consumes: `Series` (Task 2).
- Produces: `forecast_load(history_kw, horizon_steps=96, step_min=15, seed) -> Forecast` where `Forecast` = (`t0`, `load_kw`, `load_p10`, `load_p90`, `method: str`).

- [ ] **Step 1: Write the failing test**
  `test_forecast_load.py`: determinism; bands `p10 <= point <= p90`; flat history -> near-flat forecast; persistence fallback equals last value when history is shorter than one profile period.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_forecast_load.py -v`
  Expected: FAIL — forecaster not defined.
- [ ] **Step 3: Implement forecaster**
  Baseline profile-averaging forecaster (day-type average from history; persistence fallback). Analytic bands from residual std. Seeded, deterministic, no ML.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_forecast_load.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add backend/forecast_load.py backend/tests/test_forecast_load.py && git commit -m "feat: baseline load forecaster"`

---

### Task 4: Solar forecaster + tariff curve

**Files:**
- Create: `backend/forecast_solar.py`, `backend/tests/test_forecast_solar.py`

**Interfaces:**
- Consumes: `Series`, `SiteConfig` (Tasks 1–2).
- Produces: `forecast_solar(clear_sky_kw, horizon_steps, step_min, weather_factor=1.0, seed) -> Forecast-solar` (solar_kW + bands); `tariff_curve(tariff, t0) -> list[float]` (24 h price aligned to horizon).

- [ ] **Step 1: Write the failing test**
  `test_forecast_solar.py`: solar 0 at night, peak in daylight window; `weather_factor=0.5` halves point estimates; bands ordered; `tariff_curve` aligns TOU windows to horizon (peak window maps to 17–21 h offsets).
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_forecast_solar.py -v`
  Expected: FAIL — forecaster not defined.
- [ ] **Step 3: Implement solar + tariff**
  Solar: clear-sky bell profile * weather_factor * site PV capacity, seeded cloud bands. Tariff: 24 h price lookup with horizon alignment.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_forecast_solar.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add backend/forecast_solar.py backend/tests/test_forecast_solar.py && git commit -m "feat: solar forecaster and tariff curve"`

---

### Task 5: LP optimizer (scipy/HiGHS) with guards

**Files:**
- Create: `backend/optimizer.py`, `backend/tests/test_optimizer.py`

**Interfaces:**
- Consumes: `Forecast` load+solar (Tasks 3–4), `SiteConfig` (Task 1).
- Produces: `optimize(site, load_kw, solar_kw, prices, step_h, historic_peak_kw, initial_soc_pct) -> Schedule` where `Schedule` = (`charge_kw`, `discharge_kw`, `grid_kw`, `soc_pct`, `status: str` (optimal/infeasible/fallback), `objective_value`, `slack_report: dict`).

LP formulation (fixed): variables per step: grid import `g`, charge `c`, discharge `d`, SoC `s`, peak `P`, slacks for soft guards. Balance: `g + solar + d = load + c`. SoC dynamics with `charge_eff`/`discharge_eff`. Hard: `0<=c<=max_power`, `0<=d<=max_power`, `min_soc<=s<=max_soc`, `g<=max_grid_kw`. Soft (slack-penalized): terminal SoC target. Peak: `P >= g[t]` for all t AND `P >= historic_peak_kw`. Objective: energy cost - feed-in + `demand_charge * P` + `degradation_usd_per_kwh * sum(c+d)*step_h`.

- [ ] **Step 1: Write the failing test**
  `test_optimizer.py` on design reference scenario (TOU 0.10/0.35, demand 12 $/kW, 500 kWh/250 kW, peak window 17–21 h): (a) `status == "optimal"`; (b) SoC in [min, max] every step; (c) >= 70% discharge energy in peak window; (d) historic-peak trap: `historic_peak_kw` above all `g` -> `P == historic_peak_kw`, no chasing (Review Focus #3); (e) flat-price day -> total throughput ~0 (Review Focus #4); (f) zero-price day -> bounded cycle count, terminal SoC at target (Review Focus #5); (g) impossible-constraints case (demand floor above `max_grid_kw` enforced) -> `status == "infeasible"` with slack report, never a violating SoC path (Review Focus #2).
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_optimizer.py -v`
  Expected: FAIL — optimizer not defined.
- [ ] **Step 3: Implement LP optimizer**
  `optimizer.py`: sparse constraint build with `scipy.optimize.linprog` (`method="highs"`); map solution to `Schedule`; on infeasibility/exception return `status="fallback"` (hold initial SoC, grid = net load) + reason. Include heuristic fallback path (returns suboptimal but feasible schedule, `status="fallback"`).
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_optimizer.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add backend/optimizer.py backend/tests/test_optimizer.py && git commit -m "feat: LP optimizer with guards"`

---

### Task 6: Simulator + baselines + KPI computation

**Files:**
- Create: `backend/simulator.py`, `backend/tests/test_simulator.py`

**Interfaces:**
- Consumes: `Schedule`, `Series`, `SiteConfig` (Tasks 1,2,5).
- Produces: `simulate(site, series, schedule) -> KPIs` where `KPIs` = (`energy_cost`, `demand_cost`, `total_cost`, `peak_kw`, `savings_vs_no_battery_pct`, `savings_vs_heuristic_pct`, `throughput_kwh`, `min_soc_pct`, `max_soc_pct`); baselines: `no_battery_kpis(series, tariff)`, `heuristic_kpis(series, site)`.

- [ ] **Step 1: Write the failing test**
  `test_simulator.py`: (a) hand-computed 4-step case: KPI totals match manual arithmetic exactly; (b) optimized KPIs <= no-battery total on reference scenario; (c) SoC accounting identity: final SoC == initial + eff-weighted net charge (tolerance 1e-9).
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_simulator.py -v`
  Expected: FAIL — simulator not defined.
- [ ] **Step 3: Implement simulator + KPIs**
  `simulator.py`: step through schedule against actual series with efficiency-aware SoC integration; accumulate energy/demand costs; compute savings vs. no-battery and heuristic baselines. Pure/deterministic.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_simulator.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add backend/simulator.py backend/tests/test_simulator.py && git commit -m "feat: simulator and KPI baselines"`

---

### Task 7: FastAPI backend (REST seam)

**Files:**
- Create: `backend/api/__init__.py`, `backend/api/schemas.py`, `backend/api/app.py`, `backend/tests/test_api.py`

**Interfaces:**
- Consumes: all backend tasks (1–6).
- Produces: FastAPI app with `GET /config`, `PUT /config`, `POST /data/synthetic`, `POST /data/csv`, `GET /forecast`, `POST /optimize`, `GET /schedule`, `GET /kpis`, `POST /dispatch/approve` (human gate), `POST /dispatch/simulate` (advance 15 min + re-plan).

- [ ] **Step 1: Write the failing test**
  `test_api.py` (ASGI `TestClient`): full flow synthetic -> forecast -> optimize -> kpis with `total_cost <= no_battery`; dispatch without `POST /dispatch/approve` is rejected (409); after approve, `POST /dispatch/simulate` advances state and returns a re-planned schedule.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_api.py -v`
  Expected: FAIL — API not defined.
- [ ] **Step 3: Implement API**
  `app.py`: hold `SiteConfig`, current `Series`/`Forecast`/`Schedule`/`KPIs`, approval flag, sim clock in app state. Schemas mirror backend models as response models. 15-min advance: shift horizon, re-forecast, re-solve (MPC-lite). Keep endpoints idempotent where possible.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_api.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add backend/api backend/tests/test_api.py && git commit -m "feat: FastAPI REST backend"`

---

### Task 8: Magic UI dashboard (Next.js)

**Files:**
- Create: `frontend/` (Next.js app), `frontend/app/page.tsx`, `frontend/components/kpi-tiles.tsx`, `frontend/components/forecast-chart.tsx`, `frontend/components/schedule-strip.tsx`, `frontend/components/approve-gate.tsx`, `frontend/lib/api.ts`

**Interfaces:**
- Consumes: REST contract from Task 7.
- Produces: ops dashboard: `animated-grid-pattern` header band, `blur-fade` entrance, `bento-grid` KPI tiles (cost, peak, savings, SoC), `shimmer-button` "Run optimization"; approve/reject gate control; forecast-vs-actual + schedule charts.

- [ ] **Step 1: Write the failing check**
  New `frontend/lib/api.ts` typed client; `npm run build` must FAIL before components exist (record expected failure).
- [ ] **Step 2: Scaffold + install**
  `npx shadcn@latest init`; `npx shadcn@latest add @magicui/animated-grid-pattern @magicui/blur-fade @magicui/bento-grid @magicui/shimmer-button`. Wire `@/` alias.
- [ ] **Step 3: Implement dashboard**
  `page.tsx`: header band + `blur-fade` sections. `kpi-tiles.tsx`: bento-grid KPIs from `GET /kpis`. `forecast-chart.tsx` + `schedule-strip.tsx`: lightweight SVG (load/solar forecast vs. actual, charge/discharge bars, SoC line). `approve-gate.tsx`: approve/reject buttons calling `/dispatch/approve`. `lib/api.ts`: typed fetch client. `prefers-reduced-motion` media query disables non-essential animation.
- [ ] **Step 4: Run build to verify it passes**
  Run: `npm run build` (and `tsc --noEmit`)
  Expected: PASS, no TS errors; keyboard focus order + mobile layout checked.
- [ ] **Step 5: Commit**
  `git add frontend && git commit -m "feat: Magic UI ops dashboard"`

---

### Task 9: End-to-end validation + docs

**Files:**
- Create: `backend/tests/test_e2e.py`, `docs/demo-script.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: full pipeline (Tasks 1–8).
- Produces: green E2E test; 5-min demo script; README with 2-command run.

- [ ] **Step 1: Write the failing test**
  `test_e2e.py`: API test client full loop: configure -> synthetic data -> forecast -> optimize -> approve -> simulate x4 (1 h) -> KPI savings vs. no-battery > 0 and SoC bounds hold every step; schedule status optimal throughout.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_e2e.py -v`
  Expected: FAIL until integration gaps are fixed (record outcome).
- [ ] **Step 3: Harden + document**
  Fix loop breakages found. Write `docs/demo-script.md` (setup, run optimization, read KPI tiles, approve gate, advance sim) and finish `README.md` (venv, backend + frontend commands, test commands, simulated-dispatch-only warning).
- [ ] **Step 4: Run full suite**
  Run: `pytest -v` then `npm run build`
  Expected: PASS / clean build.
- [ ] **Step 5: Commit**
  `git add backend/tests/test_e2e.py docs/demo-script.md README.md && git commit -m "docs: e2e validation and demo script"` then `git tag v0.1.0-bess-standalone`.
