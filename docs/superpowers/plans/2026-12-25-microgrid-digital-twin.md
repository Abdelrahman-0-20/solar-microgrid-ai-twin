# Microgrid Digital Twin Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a runnable pandapower microgrid digital twin with Modbus OT layer, attack injection + detection, and a Magic UI dashboard.

**Architecture:** FastAPI + pandapower backend steps a discrete-time grid model and exposes physical state over Modbus TCP; attack/detector modules sit on the OT link; a Next.js + Magic UI frontend consumes WebSocket state to render the twin.

**Tech Stack:** Python 3.11/3.12 (venv), pandapower, pydantic, FastAPI, pymodbus, pytest; Next.js, Tailwind CSS, shadcn, Magic UI (`flickering-grid`, `blur-fade`, `rainbow-button`).

**Spec:** `docs/superpowers/specs/2026-12-25-microgrid-digital-twin-design.md` and `WORKFLOW.md` (project root).

## Global Constraints

- Python pinned via `.python-version` (3.14 verified by Task 1 de-risk: pandapower 3.5.6 runs on 3.14; backend uses system python, no venv required).
- All backend tests run with `pytest` from repo root and must pass before commit.
- Frontend must pass `npm run build` with no TypeScript errors before commit.
- Simulation timestep default 1 s simulation-time per step (`dt=1.0`); solver status is never swallowed.
- OT traffic is loopback-only in v1; every attack is rate-capped and documented lab-only.
- Magic UI usage: exactly 1 ambient background + at most 2 interactive effects in v1; no stacked heavy animations.
- Commits are per-task: `git add <task files> && git commit -m "<task>: <deliverable>"`.

## Review Focus

1. **Solver non-convergence under attack dispatch** — reasonable expectation: twin shows solver status and freezes/flags state rather than crashing or showing stale voltages as current. (Task 3)
2. **SOC drift between twin-visible SOC and charge-integrated SOC** — expectation: detector fires within N steps on MITM, and nominal runs never drift beyond tolerance. (Task 5)
3. **Modbus register scaling/rounding on floats** — expectation: round-trip error is bounded and tested, not silently lossy. (Task 4)
4. **Detector false positives on nominal noisy profiles** — expectation: zero `SecurityEvent`s on a clean 24 h accelerated run. (Task 5)
5. **WebSocket disconnect / slow UI** — expectation: backend keeps stepping without UI; frontend reconnects and resumes from latest `TimestepState`. (Task 6)

---

### Task 1: Repo skeleton + pandapower de-risk

**Files:**
- Create: `.python-version`, `pyproject.toml`, `backend/__init__.py`, `backend/tests/__init__.py`, `backend/tests/test_smoke.py`, `README.md`
- Modify: `.gitignore`

**Interfaces:**
- Produces for all later tasks: venv + `pytest` from repo root; `import pandapower as pp; pp.create_empty_network()` works.

- [ ] **Step 1: Write the failing test**
  Create `backend/tests/test_smoke.py` asserting `pandapower` imports, an empty network can be created, and a trivial 2-bus power flow converges (`pp.runpp` completes without raising).
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_smoke.py -v`
  Expected: FAIL — `pandapower` not installed / import error.
- [ ] **Step 3: Scaffold repo + install deps**
  `git init` on `main`; create `.python-version` with `3.12`; create venv; install `pandapower`, `pydantic`, `fastapi`, `pymodbus`, `pytest`; write `pyproject.toml` with `pytest` testpaths; extend `.gitignore` (venv, `__pycache__`, `node_modules`, `.next`). Write `README.md` skeleton (commands for backend + frontend).
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_smoke.py -v`
  Expected: PASS (toy PF converges).
- [ ] **Step 5: Commit**
  `git add .python-version pyproject.toml backend .gitignore README.md && git commit -m "chore: repo skeleton and pandapower smoke"`

---

### Task 2: Grid model + profiles (pandapower)

**Files:**
- Create: `backend/grid/__init__.py`, `backend/grid/network.py`, `backend/grid/profiles.py`, `backend/tests/test_grid.py`

**Interfaces:**
- Consumes: Task 1 venv + pandapower.
- Produces: `build_network(config: GridConfig) -> pandapower network`; `solar_output_kw(t_s: float, capacity_kw: float, seed: int) -> float`; `load_demand_kw(t_s: float, base_kw: float, seed: int) -> float`. `GridConfig` defined in `backend/grid/network.py` as a `pydantic` model (buses, lines, PV kWp, battery kWh + kW, base load kW, seed).

- [ ] **Step 1: Write the failing test**
  In `backend/tests/test_grid.py`: (a) built network runs `runpp` and all bus voltages are in [0.9, 1.1] p.u. at noon peak PV; (b) `solar_output_kw` is deterministic for same seed and 0 at night, peak near noon; (c) `load_demand_kw` shows morning + evening peaks, deterministic.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_grid.py -v`
  Expected: FAIL — modules not defined.
- [ ] **Step 3: Implement grid module**
  `network.py`: 2–4 bus LV network (slack + PV bus as `sgen` + battery bus as `sgen` + load bus), `GridConfig` pydantic model. `profiles.py`: seeded bell-curve solar with cloud noise + double-peak load profile. Keep functions pure and deterministic.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_grid.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add backend/grid backend/tests/test_grid.py && git commit -m "feat: pandapower grid model and profiles"`

---

### Task 3: Simulation engine + SOC + invariants

**Files:**
- Create: `backend/engine/__init__.py`, `backend/engine/engine.py`, `backend/engine/invariants.py`, `backend/tests/test_engine.py`

**Interfaces:**
- Consumes: `build_network`, `solar_output_kw`, `load_demand_kw` from Task 2.
- Produces: `class SimulationEngine(net, config)` with `step(dt: float = 1.0) -> TimestepState`; `TimestepState` pydantic model (`t_s`, `pv_kw`, `battery_kw`, `soc_pct`, `voltages_pu: dict[str,float]`, `line_loading_pct: dict`, `losses_kw`, `solver_status: str`). `check_invariants(state: TimestepState, expected_soc_pct: float) -> list[str]` returning violation names.

- [ ] **Step 1: Write the failing test**
  In `backend/tests/test_engine.py`: (a) SOC rises under constant charge dispatch and falls under discharge; (b) SOC clamped to [0,100]; (c) non-convergent / out-of-band case is recorded in `check_invariants`, not raised; (d) two runs with same seed produce identical state sequences.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_engine.py -v`
  Expected: FAIL — engine not defined.
- [ ] **Step 3: Implement engine**
  `engine.py`: loop that sets sgen/load from profiles, runs `runpp`, updates SOC with efficiency/C-rate, builds `TimestepState`; on `LoadflowNotConverged` record `solver_status="failed"` and keep prior voltages. `invariants.py`: voltage band [0.9,1.1], SOC bounds, power-balance residual tolerance.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_engine.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add backend/engine backend/tests/test_engine.py && git commit -m "feat: simulation engine with SOC dynamics"`

---

### Task 4: Modbus OT layer + register map

**Files:**
- Create: `docs/register-map.md`, `backend/ot/__init__.py`, `backend/ot/server.py`, `backend/ot/client.py`, `backend/tests/test_ot.py`

**Interfaces:**
- Consumes: `TimestepState` from Task 3.
- Produces: `class ModbusTwinServer` with `start()`, `stop()`, `update_state(state: TimestepState) -> None`; `class ModbusTwinClient` with `connect()`, `read_state() -> dict[str, float]`, `close()`. Register map doc lists ranges + float scaling (paired registers).

- [ ] **Step 1: Write the failing test**
  In `backend/tests/test_ot.py`: start server on an ephemeral localhost port, update with a known `TimestepState`, read via client, assert SOC/PV/voltage within documented rounding tolerance. Add a second test asserting register map doc exists and names every field the client reads.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_ot.py -v`
  Expected: FAIL — OT modules not defined.
- [ ] **Step 3: Implement OT layer**
  Write `docs/register-map.md` first (PV, battery, SOC, per-bus voltage, loading; int16/float-pair scaling). Implement server with `pymodbus` holding registers; client polls and decodes. Loopback-only, fixed host `127.0.0.1`.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_ot.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add docs/register-map.md backend/ot backend/tests/test_ot.py && git commit -m "feat: Modbus OT layer and register map"`

---

### Task 5: OT attacks + detectors

**Files:**
- Create: `backend/security/__init__.py`, `backend/security/attacks.py`, `backend/security/detectors.py`, `backend/tests/test_security.py`

**Interfaces:**
- Consumes: OT client/server from Task 4; `check_invariants` from Task 3.
- Produces: `Attack` protocol (`name: str`, `start()`, `stop()`, `is_active() -> bool`) with `MitmSpoofAttack`, `DosFloodAttack`, `ReplayStaleAttack`; `class Detector` with `observe(physical: TimestepState, observed: dict[str,float]) -> list[SecurityEvent]`; `SecurityEvent` pydantic model (`t_s`, `attack: str`, `invariant: str`, `severity: str`, `physical_value: float`, `observed_value: float`).

- [ ] **Step 1: Write the failing test**
  In `backend/tests/test_security.py`: (a) each attack, when active, causes its detector to emit the expected invariant event within N=10 steps; (b) a clean nominal 200-step run emits zero `SecurityEvent`s; (c) stopping the attack and re-reading restores agreement within tolerance.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_security.py -v`
  Expected: FAIL — security modules not defined.
- [ ] **Step 3: Implement attacks + detectors**
  `attacks.py`: MITM rewrites SOC/PV registers in transit (in-process proxy or server-side shadow), DoS rate-limited request flood against server, replay re-sends frozen frame buffer. All rate-capped, loopback-only. `detectors.py`: SOC-vs-integrated-charge check, freshness/monotonic-counter check, PV-vs-profile bound check.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_security.py -v`
  Expected: PASS with no false positives.
- [ ] **Step 5: Commit**
  `git add backend/security backend/tests/test_security.py && git commit -m "feat: OT attacks and invariant detectors"`

---

### Task 6: FastAPI backend + WebSocket streaming

**Files:**
- Create: `backend/api/__init__.py`, `backend/api/schemas.py`, `backend/api/app.py`, `backend/tests/test_api.py`

**Interfaces:**
- Consumes: `SimulationEngine` (Task 3), OT client (Task 4), `Detector` (Task 5).
- Produces: FastAPI app with `GET /state`, `POST /simulate/start`, `POST /simulate/pause`, `POST /simulate/step`, `POST /attack/start`, `POST /attack/stop`, `GET /events`; WebSocket `WS /ws` broadcasting `TimestepState` then `SecurityEvent`s. Schemas in `api/schemas.py` mirror backend models.

- [ ] **Step 1: Write the failing test**
  In `backend/tests/test_api.py` (ASGI `TestClient`): start -> step x3 -> `/state` returns matching `t_s`; attack start/stop round-trips; WS connect receives at least one state message; engine keeps stepping while WS is disconnected.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_api.py -v`
  Expected: FAIL — API not defined.
- [ ] **Step 3: Implement API**
  `app.py`: hold one `SimulationEngine` + OT client + detector in app state; background asyncio task steps the engine at configured rate; fan out to WS subscribers. Keep control endpoints idempotent (start when running is a no-op success).
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_api.py -v`
  Expected: PASS.
- [ ] **Step 5: Commit**
  `git add backend/api backend/tests/test_api.py && git commit -m "feat: FastAPI control and WebSocket streaming"`

---

### Task 7: Magic UI dashboard (Next.js)

**Files:**
- Create: `frontend/` (Next.js app), `frontend/app/page.tsx`, `frontend/components/single-line-diagram.tsx`, `frontend/components/state-chart.tsx`, `frontend/components/attack-panel.tsx`, `frontend/components/event-log.tsx`, `frontend/lib/api.ts`

**Interfaces:**
- Consumes: REST + `WS /ws` contract from Task 6 (schemas in `backend/api/schemas.py`).
- Produces: dashboard page that renders live `TimestepState` + `SecurityEvent` stream; attack controls call `POST /attack/start|stop`; twin-vs-physical divergence badge reflects detector events.

- [ ] **Step 1: Write the failing check**
  Add a build/type check test: `npm run build` must pass and `lib/api.ts` must type-check against a sample `TimestepState` payload (add a `pnpm/npm test` script or `tsc --noEmit` gate). Record expected failure before components exist.
- [ ] **Step 2: Scaffold + install**
  Run: `npx shadcn@latest init` then `npx shadcn@latest add @magicui/flickering-grid`, `@magicui/blur-fade`, `@magicui/rainbow-button`. Wire `@/` alias.
  Expected: scaffold present; components in `frontend/components/ui/`.
- [ ] **Step 3: Implement dashboard panels**
  `page.tsx`: `flickering-grid` background + `blur-fade` panels. `single-line-diagram.tsx`: SVG PV/battery/load buses with live kW values. `state-chart.tsx`: lightweight SVG time-series (PV, SOC, voltage). `attack-panel.tsx`: controls per attack + divergence badge. `event-log.tsx`: security events list. `lib/api.ts`: WS client with reconnect + last-state resume.
- [ ] **Step 4: Run build to verify it passes**
  Run: `npm run build` (and `tsc --noEmit`)
  Expected: PASS, no TS errors. Check mobile layout + keyboard access manually.
- [ ] **Step 5: Commit**
  `git add frontend && git commit -m "feat: Magic UI dashboard for live twin"`

---

### Task 8: End-to-end hardening + demo docs

**Files:**
- Create: `docs/demo-script.md`, `backend/tests/test_e2e.py`
- Modify: `README.md`

**Interfaces:**
- Consumes: full pipeline from Tasks 1–7.
- Produces: green E2E test (nominal run -> MITM -> detection -> stop -> resync) and a 5-minute demo script; README documents the 2-command run.

- [ ] **Step 1: Write the failing test**
  `backend/tests/test_e2e.py`: full loop through API test client: step nominal, start MITM attack, assert `SecurityEvent` appears in `GET /events`, stop attack, assert observed converges to physical within tolerance.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_e2e.py -v`
  Expected: FAIL until hardening fixes (or PASS immediately if loop already holds — then just document).
- [ ] **Step 3: Harden + document**
  Fix any loop breakage found (ordering, tolerances, resync). Write `docs/demo-script.md` (0:00 setup, 0:30 nominal charts, 2:00 MITM injection, 3:30 detection + divergence badge, 4:30 stop/resync) and finish `README.md` (venv setup, backend + frontend commands, how to run tests, lab-only attack warning).
- [ ] **Step 4: Run full suite**
  Run: `pytest -v` then `npm run build`
  Expected: PASS / clean build.
- [ ] **Step 5: Commit**
  `git add backend/tests/test_e2e.py docs/demo-script.md README.md && git commit -m "docs: e2e hardening and demo script"` then `git tag v0.1.0`.

---

## v0.2 — AI milestone (Tasks 9–10)

v0.2 adds the learned layer on top of the deterministic v0.1 twin. Both tasks consume the `TimestepState` history produced by Tasks 3–6 and must report evaluation metrics on held-out data — no metric, no merge.

### Task 9: Solar + load forecasting

**Files:**
- Create: `backend/ai/__init__.py`, `backend/ai/features.py`, `backend/ai/forecaster.py`, `backend/tests/test_forecaster.py`
- Modify: `backend/api/app.py` (add `GET /forecast`), `frontend/components/state-chart.tsx` (forecast overlay)

**Interfaces:**
- Consumes: `TimestepState` history from `SimulationEngine` (Task 3) via `GET /state` / `WS /ws`.
- Produces: `build_features(history: list[TimestepState], horizon: int = 12) -> list[list[float]]`; `class Forecaster` with `fit(history: list[TimestepState]) -> None`, `predict(history: list[TimestepState]) -> Forecast` where `Forecast` pydantic model is (`horizon_steps: int`, `pv_kw: list[float]`, `load_kw: list[float]`, `trained_on_steps: int`, `mae_pv_kw: float`, `mae_load_kw: float`). API: `GET /forecast` returns the latest `Forecast`.

- [ ] **Step 1: Write the failing test**
  In `backend/tests/test_forecaster.py` (seeded, deterministic): generate 14 days of `TimestepState` history at `dt=900 s` (or document accelerated equivalent), split 80/20 chronologically (never shuffled — no leakage), `fit` on train, assert `predict` returns `horizon_steps=12` values with `mae_pv_kw` and `mae_load_kw` below thresholds fixed from a naive persistence baseline (e.g. beats persistence by >= 20% on the seed). Assert train/test day boundaries are disjoint.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_forecaster.py -v`
  Expected: FAIL — `ai` modules not defined.
- [ ] **Step 3: Implement forecaster**
  `features.py`: lag features + time-of-day/day-of-week + recent PV/load harmonics, all computed from history strictly before predict time. `forecaster.py`: scikit-learn `HistGradientBoostingRegressor` (one per target) trained on the chronologic split; compute held-out MAE per target. Keep the model artifact out of the repo (train at startup from stored history or `joblib` sidecar, gitignored).
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_forecaster.py -v`
  Expected: PASS with MAE beating persistence baseline on the seeded split.
- [ ] **Step 5: Expose + commit**
  Wire `GET /forecast` in `api/app.py` (fit once from accumulated history, then serve `predict`); overlay forecast band in `state-chart.tsx`. Run `pytest -v` + `npm run build`. Then: `git add backend/ai backend/tests/test_forecaster.py backend/api/app.py frontend/components/state-chart.tsx && git commit -m "feat: solar and load forecasting (v0.2)"`.

### Task 10: ML anomaly detection (rules → learned)

**Files:**
- Create: `backend/ai/detector_ml.py`, `backend/tests/test_detector_ml.py`
- Modify: `backend/security/detectors.py` (add dispatch), `backend/api/app.py` (`GET /events` includes `detector` source)

**Interfaces:**
- Consumes: `Detector.observe(physical: TimestepState, observed: dict[str, float]) -> list[SecurityEvent]` interface from Task 5; attack streams from `backend/security/attacks.py`.
- Produces: `class MLDetector` implementing the same `observe` signature, emitting `SecurityEvent` with `detector="ml"` (vs `"rule"`). Rule detector remains the fallback; `SecurityEvent` gains `source: Literal["rule", "ml"]` field.

- [ ] **Step 1: Write the failing test**
  In `backend/tests/test_detector_ml.py`: (a) fit `MLDetector` on 7 days nominal history, then assert each attack (MITM / DoS / replay, Tasks 5) gets flagged within N=15 steps; (b) assert zero false positives on a held-out 2-day nominal run; (c) assert `source` field distinguishes `rule` vs `ml` events on the same attack window.
- [ ] **Step 2: Run test to verify it fails**
  Run: `pytest backend/tests/test_detector_ml.py -v`
  Expected: FAIL — `detector_ml` not defined.
- [ ] **Step 3: Implement ML detector**
  `detector_ml.py`: feature vector from twin-visible state (SOC, PV, voltages, inter-frame deltas, freshness counter), scikit-learn `IsolationForest` fit on nominal data only, contamination threshold stored from validation (not hand-tuned per attack). Wire dispatch in `security/detectors.py` so `observe` can call rule + ML and tag `source`; keep rule path untouched so the deterministic baseline in Task 5 still passes.
- [ ] **Step 4: Run test to verify it passes**
  Run: `pytest backend/tests/test_detector_ml.py backend/tests/test_security.py -v`
  Expected: PASS — ML flags attacks with no nominal false positives; rule-detector tests unchanged.
- [ ] **Step 5: Commit**
  `git add backend/ai/detector_ml.py backend/tests/test_detector_ml.py backend/security/detectors.py backend/api/app.py && git commit -m "feat: ML anomaly detection alongside rule detector (v0.2)"` then `git tag v0.2.0`.
