# BESS Optimizer — System Design (standalone, FastAPI + Next.js)

**Date:** 2026-12-25
**Status:** Draft
**Owner:** lead
**Relates to:** [BESS Optimizer twin-integrated design](2026-12-25-bess-optimizer-design.md) (alternate variant in same workspace), twin design (`2026-12-25-microgrid-digital-twin-design.md`)

> This is the **standalone variant** pasted by the user on 2026-12-25, written into this workspace (`Microgrid Digital Twin Project`) as-is except paths point here instead of `Full-Automation`. It coexists with the twin-integrated variant; pick one before implementation. This variant is a **new standalone project** (own data ingest, simulator, and dashboard); the other variant reuses the existing pandapower twin engine.

## 1. Intent

A **standalone Battery Energy Storage Optimizer**: configure a site (battery, tariff, limits), ingest load/solar data (synthetic or CSV), forecast 24 h ahead, compute a cost/peak-minimizing dispatch schedule via LP, backtest it against baselines in a simulator, and surface it in a Magic UI dashboard. Dispatch is **simulated only in v1** with a **human review gate** — no auto-dispatch to a real BMS.

**Success when demonstrated:** a user configures a demo site, runs the 7-step loop, reviews the schedule and KPIs, and sees quantified savings vs. baselines on the dashboard.

## 2. Design calls (C1–C8) — correctable

| # | Call | Value |
|---|---|---|
| C1 | Setting | Commercial behind-the-meter |
| C2 | Resolution / horizon | 15 min / 24 h (96 steps) |
| C3 | Demo battery | 500 kWh / 250 kW |
| C4 | Tariff | Time-of-use + demand charge |
| C5 | Data | Synthetic generator + CSV ingest |
| C6 | Forecast | Baseline statistical forecasters (no ML in v1) |
| C7 | Dispatch | Simulated only (no live BMS) |
| C8 | Approval | Human review gate (step 6) before any dispatch |

Changing any call changes downstream tasks in the plan.

## 3. Workflow (7 steps, 15-min loop)

```
1 Configure site (battery / tariff / limits)
   -> 2 Ingest (synthetic / CSV)
   -> 3 Forecast 24 h (load + solar)
   -> 4 Optimize (LP via scipy/HiGHS)
   -> 5 Simulate / backtest vs. baselines
   -> 6 Human reviews (approve / adjust / reject)
   -> 7 Simulated dispatch -> advance 15 min -> re-plan (MPC-lite)
```

No auto-dispatch in v1 — step 6 is a human gate. Rolling re-plan every 15 min sim-time (MPC-lite): shift horizon, re-forecast, re-solve.

## 4. Approaches (pick one)

| | Approach | Trade-off |
|---|---|---|
| **A (recommended)** | **FastAPI (Python) + Next.js** | Python owns forecast + LP, React owns Magic UI. Two runtimes, clean REST seam. |
| B | All-Python + Streamlit | Fastest, but Magic UI is React-only — rewrite later. |
| C | All-TypeScript | One runtime, but no scipy/HiGHS parity, weaker numerics. |

**Choice: A** (recommended) — the only option that gets scipy/HiGHS numerics *and* Magic UI without a rewrite.

## 5. Optimizer

**LP via scipy/HiGHS** (not heuristic / MILP / stochastic MPC): 96 steps ≈ 300 variables, millisesond solve, explainable schedule. Heuristic kept only as a fallback path. Key guards:

- `P_peak >= historic monthly peak` — demand-charge term cannot be gamed below the already-incurred peak.
- **Terminal SoC target** — plan must end at a usable SoC (no draining the battery to fake savings).
- **Throughput $/kWh cost** — linear degradation penalty stops wasteful cycling on tiny spreads.
- **Slack variables** — forecast spikes never crash the solver (soft constraints with penalties, hard bounds stay hard).

## 6. Architecture

```
[ SiteConfig: battery / tariff / limits ]
            |
            v
[ Data ingest (synthetic gen / CSV) ] -> [ Forecasters (baseline statistical) ]
            |                                          |
            v                                          v
[ Simulator (backtest, SoC dynamics) ] <- [ LP optimizer (scipy/HiGHS) ]
            |                                          |
            +----------------[ Human gate ]------------+
            |                                          |
            v                                          v
        [ FastAPI API ] -----------------> [ Next.js + Magic UI dashboard ]
```

Layers: `models` (SiteConfig, Forecast, Schedule, KPIs) -> `data` -> `forecast` -> `optimizer` (LP) -> `simulator` -> `api` -> `frontend`. REST seam between Python and React.

## 7. Magic UI (dashboard, not marketing)

Per the magic-ui skill — 1 core + 1 supporting, restrained for an ops tool:

- `animated-grid-pattern` — header band only
- `blur-fade` — entrance animation
- `bento-grid` — KPI tiles (cost, peak, savings, SoC)
- `shimmer-button` — "Run optimization"

Explicitly **no** globe / warp / marquee / particles; `prefers-reduced-motion` honored. Charts are lightweight SVG (forecast vs. actual, schedule strip, SoC trajectory). Semantic HTML, labeled controls, keyboard-reachable.

## 8. Testing strategy

- Unit: SiteConfig validation, CSV ingest, forecasters (determinism, bands), LP on reference scenario (shape assertions), simulator SoC accounting.
- Integration: optimizer -> simulator end-to-end (KPIs match recomputed totals); API round-trip.
- Frontend: typecheck + build; smoke-render KPI tiles from sample payload.
- TDD: failing test first, per task; the 5 failure modes below each pinned by a named test.

## 9. Risks

- LP infeasibility from contradictory SoC/peak guards -> slack variables + explicit infeasible status (never silent).
- Forecast spikes -> slack + re-plan; simulator must never see a plan that violates hard SoC/C-rate bounds.
- Two runtimes (Python + Node) -> keep REST contract in one shared schema file; CI runs backend tests + frontend build.
