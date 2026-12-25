# Microgrid Digital Twin — Project Workflow

**Date:** 2026-12-25
**Stack:** Python (pandapower, FastAPI, pymodbus) + Next.js (Magic UI, shadcn, Tailwind)

## Workflow at a glance

```
Phase 0  Setup & de-risk        -> venv, git, pandapower smoke test, repo skeleton
Phase 1  Grid model             -> pandapower network + PV/battery/load profiles
Phase 2  Simulation engine      -> time-step loop, SOC dynamics, invariant checks
Phase 3  OT layer               -> Modbus register map, server/client, MQTT telemetry
Phase 4  Security lab           -> MITM/DoS/replay attacks + detectors + events
Phase 5  Backend API            -> FastAPI + WebSocket streaming
Phase 6  Dashboard (Magic UI)   -> Next.js app, panels, charts, attack controls
Phase 7  Hardening & demo       -> E2E run, README demo script, docs, tag v0.1
```

Each phase ends with: tests green + a commit. Phases 1–4 are Python-only and testable without the UI. Phases 5–6 unlock the demo. Nothing in Phase 6 blocks the simulation from being verified headless first.

## Phase detail

### Phase 0 — Setup & de-risk (0.5 day)
- Create git repo on `main`, `docs/` structure, `.gitignore` (Python + Node + venv).
- Python 3.11/3.12 venv; install `pandapower`, `pydantic`, `fastapi`, `pymodbus`, `pytest`. **Validate `pandapower` imports and runs a toy power flow** — if it fails on 3.14, the venv pin is non-negotiable.
- Frontend scaffold: `npx shadcn@latest init`, then add 2–3 Magic UI components only (`flickering-grid`, `blur-fade`, `rainbow-button`). One hero effect + one ambient background, per magic-ui guidance.
- Deliverable: `README.md` with exact commands to run backend + frontend.

### Phase 1 — Grid model
- `grid/network.py`: pandapower net (slack, lines, loads, sgens for PV + storage). Seedable.
- `grid/profiles.py`: solar curve (bell + cloud noise), load profile (morning/evening peaks), deterministic from seed.
- Tests: known-case PF converges; voltages in [0.9, 1.1] p.u. under nominal profiles; profile determinism.

### Phase 2 — Simulation engine
- `engine/engine.py`: `step(dt) -> TimestepState`; SOC integration with C-rate/efficiency; records solver status and losses.
- `engine/invariants.py`: voltage band, SOC bounds, power-balance residual. Violations become events, not crashes.
- Tests: SOC monotonicity under constant dispatch; non-convergent case flagged, not raised.

### Phase 3 — OT layer
- `docs/register-map.md` written first: register ranges, scaling, pairing for floats.
- `ot/server.py` + `ot/client.py`: Modbus TCP server exposing physical state; client reads it as the twin's field view.
- `ot/mqtt.py`: optional telemetry publish (keep minimal; may ship in Phase 5).
- Tests: server/client round-trip matches `TimestepState`; register map ↔ code consistency.

### Phase 4 — Security lab
- `security/attacks.py`: `mitm_proxy`, `dos_flood`, `replay_stale` behind one interface; each bounded (duration, rate caps) so the lab stays safe on loopback.
- `security/detectors.py`: invariant monitors (SOC-vs-charge, freshness, PF-bound) emitting `SecurityEvent`.
- Tests: each attack triggers its detector within N steps; no attack -> no false positives on nominal run.

### Phase 5 — Backend API
- `api/app.py`: FastAPI app; REST for control, WebSocket `/ws` for streaming `TimestepState` + `SecurityEvent`.
- `api/schemas.py`: pydantic contract shared with frontend types.
- Tests: ASGI client start/pause/step/attack flow; WS emits in order.

### Phase 6 — Dashboard (Magic UI)
- `frontend/app/`: Next.js shell with `flickering-grid` background.
- Panels: single-line diagram (PV/battery/load/freq), time-series chart, twin-vs-physical divergence badge, attack controls (`rainbow-button`), event log.
- Accessibility: semantic HTML, labels, keyboard-reachable controls; mobile layout checked.
- Deliverable: demo runnable via 2 commands (backend + frontend).

### Phase 7 — Hardening & demo
- Full E2E: start -> run nominal -> inject MITM -> detector fires -> stop attack -> resync.
- `docs/demo-script.md`: 5-minute narrated walkthrough (what to click, what to point at).
- Tag `v0.1.0`; open follow-ups (Docker OT segmentation, DNP3/IEC 61850 adapters) as issues, not scope creep.

## Rules of the workflow

- TDD per feature: failing test → minimal code → green → commit.
- One phase, one reviewable commit set. Revert to last green on red.
- Security work stays on loopback/localhost in v1; attack code is rate-capped and documented as lab-only.
- No silent solver failures: `solver_status` is part of every state record and every chart.

## BESS Optimizer track (on top of Phases 1–7)

The BESS Optimizer predicts load + solar for a 24 h horizon, then computes a charge/discharge dispatch schedule minimizing energy cost + demand charge (see `docs/superpowers/specs/2026-12-25-bess-optimizer-design.md` and the plan `docs/superpowers/plans/2026-12-25-bess-optimizer.md`).

```
Phase B1  Tariff + economics        -> hourly prices, demand charge, degradation penalty
Phase B2  Forecasters               -> solar + load 24 h forecasts with P10–P90 bands (seeded, deterministic)
Phase B3  LP optimizer              -> proven-feasible dispatch schedule + solver status
Phase B4  Dispatch controller       -> plan execution on engine, rolling re-plan triggers
Phase B5  API + dashboard panel     -> /forecast /optimize /schedule /savings + BESS panel (Magic UI)
Phase B6  E2E savings validation    -> 24 h optimized run vs. no-battery + naive baselines
```

Insertion into twin phases: B1–B4 are Python-only and land after Phase 4 (engine + OT stable); B5 extends Phase 5 (API) and Phase 6 (dashboard); B6 closes with Phase 7 hardening. B1–B3 can be built/tested headless with zero UI dependency.

### Phase detail (BESS)
- **B1 — Tariff + economics:** `bess/tariff.py`: 24 h price curve ($/kWh), demand charge ($/kW), feed-in price; `BatteryParams` (capacity, C-rate, SOC window, efficiencies, degradation $/kWh). Tests: bill math on hand-computed cases (energy + demand term).
- **B2 — Forecasters:** `bess/forecast.py`: bell-profile solar + weather correction + persistence fallback; double-peak load profile + persistence fallback. Pure, seeded. Tests: determinism, P10 ≤ point ≤ P90, night solar = 0, persistence fallback exact.
- **B3 — LP optimizer:** `bess/optimizer.py` (+ `baselines.py`): LP minimize weighted cost + demand charge + degradation s.t. SOC dynamics/efficiency/C-rate/grid import bound. Solver status + infeasibility fallback. Tests: §8 design scenario pins charge-overnight/discharge-at-peak shape; infeasible case returns fallback + reason; baselines match hand math.
- **B4 — Dispatch controller:** `bess/controller.py`: executes plan on `SimulationEngine`, re-plans on horizon slide / deviation tolerance / invariant violation. Tests: full-day SOC bounds respected; re-plan fires on forced deviation; no dispatch oscillation.
- **B5 — API + dashboard:** `POST /optimize`, `GET /forecast|/schedule|/savings` on existing FastAPI; BESS panel in Next.js (forecast-vs-actual chart, dispatch strip, savings badges, optimizer controls). Tests: API round-trip (optimize -> schedule matches engine); frontend build clean.
- **B6 — E2E savings validation:** 24 h accelerated run: optimized vs. no-battery vs. naive rule on identical profiles. Tests: optimized cost ≤ both baselines; peak import strictly lower; savings report matches engine-accumulated totals within tolerance.

Each B-phase ends with: tests green + a commit (same discipline as Phases 0–7). Solver dependency de-risked in B1 (install + solve a 2-variable LP in venv before any optimizer code).

## Definition of done (v0.1)

- [ ] Backend runs `pytest` green; frontend builds clean.
- [ ] Nominal 24 h (accelerated) run completes; charts render from real PF output.
- [ ] All 3 attacks demonstrable from dashboard; detectors fire; event log records them.
- [ ] README + demo script let a fresh clone run the full loop.
