# Microgrid Digital Twin — System Design

**Date:** 2026-12-25
**Status:** Draft for approval
**Owner:** lead

## 1. Intent

Build a runnable, demonstrable **microgrid digital twin** that couples a pandapower power-flow model (solar PV + battery storage + loads) to a live OT communication layer, injects OT attacks, and visualizes the whole loop in an animated React dashboard built with Magic UI components. The twin must make power-flow physics and OT security visible in the same view.

**Success when demonstrated:** a viewer can watch solar output, battery SOC, and load vary over time, trigger a Modbus attack (e.g. MITM or DoS) from the dashboard, and see the twin's state diverge from physical truth in near-real time — then recover.

## 2. Goals / Non-goals / Anti-goals

**Goals:**
- Time-stepped pandapower simulation (steady-state power flow per step) of a small LV microgrid.
- A twin loop: physical model -> OT protocol -> twin state -> dashboard, with measurable latency.
- OT security lab: at least 3 repeatable attacks (MITM/spoofing, DoS, replay/stale-data) + detection via invariant checks.
- Magic UI dashboard: real-time single-line diagram, PV/battery/load charts, attack panel, event log.

**Non-goals (v1):**
- Full transient/EMTP simulation; hardware-in-the-loop; utility-scale grids; cloud deployment.
- Hardening production OT; this is a lab twin, not a certified grid controller.

**Anti-goals:**
- No mock data presented as simulation; every number traces to pandapower or an OT payload.
- No silent failures: solver non-convergence and protocol errors surface in UI + logs.

## 3. Constraints

- Language: Python backend + React/Next.js frontend (Magic UI prerequisite).
- Power flow: `pandapower` (pin Python to 3.11/3.12 via venv; verify on day 1 — 3.14 likely unsupported by native deps).
- OT primary protocol: **Modbus TCP** (`pymodbus`). Secondary: MQTT telemetry (`paho-mqtt`).
- Simulation mode v1: discrete time-step loop (1 s nominal, configurable), not real-time hardware.
- All docs in `docs/superpowers/`; code is TDD with frequent commits.

## 4. Approaches considered

**A. Monolithic Python (Streamlit + pandapower).** Fast, single language, but fails the Magic UI requirement and makes OT layering harder to demo cleanly.

**B. Python backend + React frontend (chosen).** FastAPI + pandapower serves state over REST/WebSocket; Next.js + Magic UI renders. Slightly more moving parts, but it is the only option that satisfies both pandapower and Magic UI honestly, and the API split is itself a good OT abstraction (SCADA-style HMI vs. controller).

**C. Full co-simulation (pandapower + mosaik + real Modbus PLCs in Docker).** Most faithful, but heavy: Docker networking + PLC images + orchestration for a v1 demo. Deferred; Modbus server/client in-process gives the same attack surface with far less ops weight.

**Choice: B, with Modbus client/server in the backend.** If v1 succeeds, C is the natural scale-up path.

## 5. System architecture

```
[ PV / Battery / Load profiles ]
            |
            v
[ pandapower grid model ] --(steady-state PF per step)--> [ physical state ]
            ^                                                      |
            | control (battery dispatch)                         | Modbus TCP (registers)
[ Simulation engine ] <------------------> [ OT layer: Modbus server/client, MQTT ]
            |                                                      |
            | state + events                                     | attack injector (MITM proxy, DoS, spoof)
            v                                                      v
[ FastAPI + WebSocket ] -----------------> [ Next.js + Magic UI dashboard ]
```

### Layers

1. **Grid model (`grid/`).** pandapower network: slack bus, 1–2 lines, PV buses (`sgen`), battery (`storage`/`sgen` with SOC dynamics outside PF), `load` buses. Deterministic profiles from `pandas` + seeded RNG.
2. **Simulation engine (`engine/`).** Steps the model at configured dt. Owns battery SOC integration, PV/load profile lookup, PF solve, and invariant checks (voltage limits, SOC bounds, power balance residual). Emits immutable `TimestepState` records.
3. **OT layer (`ot/`).** `ModbusServer` exposing PV output, SOC, load, bus voltages as holding/input registers; `ModbusClient` as twin's view of the field. MQTT publisher for lightweight telemetry. Register map is versioned (`docs/register-map.md`).
4. **Security layer (`security/`).** Attack strategies behind a common `Attack` interface: `mitm_spoof` (proxy rewriting registers), `dos_flood` (rate-limited flood), `replay_stale` (freeze/replay old frames). Each attack has `start()/stop()/observe()`. **Detection** = invariant monitor comparing twin-visible state vs. physical state; divergence + invariant violations raise `SecurityEvent`.
5. **API (`api/`).** FastAPI: `GET /state`, `POST /simulate/{start,pause,step}`, `POST /attack/{start,stop}`, `GET /events`; WebSocket `/ws` pushes `TimestepState` + events. OpenAPI as contract.
6. **Dashboard (`frontend/`).** Next.js + Tailwind + shadcn + Magic UI: hero/turbine single-line SVG, `flickering-grid` background, `blur-fade` panels, `rainbow-button` for attack trigger, animated charts (lightweight SVG, no heavy chart lib in v1). Polls WS; shows twin-vs-physical divergence badge.

## 6. Data model (core types)

- `GridConfig` (via `pydantic`): buses, lines, PV capacity, battery capacity/C-rate, load profile params, dt, seed.
- `TimestepState`: `t`, PV kW per unit, battery kW, SOC %, per-bus voltage p.u., line loading %, losses kW, solver status.
- `SecurityEvent`: `t`, attack id, type, detected-by (invariant id), severity, physical vs. observed values.
- Modbus register map: documented ranges; floats as paired registers with fixed scaling.

## 7. OT security model (v1)

| Attack | Vector | Twin effect | Detection |
|--------|--------|-------------|-----------|
| MITM spoof | Proxy rewrites Modbus holding regs (SOC/PV) | Twin dispatches battery on false SOC | SOC vs. integrated-charge invariant; PV vs. profile bound |
| DoS flood | Flood Modbus server with requests | Stale telemetry, missed steps | Inter-arrival / timeout monitor; missed-step counter |
| Replay/stale | Re-send old frames | Frozen SOC/voltage in twin | Monotonic-counter / timestamp freshness check |

Network segmentation note: in v1 all OT traffic is loopback/in-process; the design keeps a `NetworkSegment` seam so Docker networks (C) can be added without changing `Attack`/`Detector` interfaces.

## 8. Testing strategy

- Unit: PF convergence on known case; SOC integration; detector invariants.
- Integration: Modbus server/client round-trip; attack -> detection end-to-end (in-memory ASGI test client).
- Frontend: typecheck + build; smoke test WS rendering (Playwright optional in v1).
- Each feature lands with its failing test first (TDD, per writing-plans).

## 9. Left to the builder (plan decides)

- Exact pandapower network topology params, profile generation method, register scaling factors.
- Which Magic UI components map to which panels (see plan Task structure).
- Mitigation demos: `stop attack` + `resync twin` flow; alarm thresholds.

## 10. Risks

- pandapower native deps vs. Python 3.14 -> pin 3.11/3.12 in venv; verify in plan Task 1.
- PF non-convergence under attack-induced dispatch -> solver status is first-class state; UI must handle it.
- Magic UI + animation stacking hurting perf -> keep to 1 hero effect + 1 ambient background (per magic-ui skill).
