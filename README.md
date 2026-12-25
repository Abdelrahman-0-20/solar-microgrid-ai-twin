# Microgrid Digital Twin — Solar + OT Security

[![Python](https://img.shields.io/badge/Python-3.11+-blue?style=flat-square)](https://www.python.org) [![pandapower](https://img.shields.io/badge/pandapower-3.5.6-2f80ed?style=flat-square)](https://www.pandapower.org/) [![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square)](https://fastapi.tiangolo.com) [![Next.js](https://img.shields.io/badge/Next.js-16-black?style=flat-square)](https://nextjs.org)

A runnable digital twin of a small low-voltage microgrid (solar PV + battery storage + loads) built on [pandapower](https://www.pandapower.org/), with a Modbus OT layer, a lab for OT attacks with invariant-based detection, and an AI layer (forecasting + anomaly detection) served through a live Magic UI dashboard.

> Lab-only: OT attack simulations run on loopback (`127.0.0.1`) with rate caps. Do not point them at real equipment.

## Table of Contents

- [Overview](#overview)
- [Key Features](#key-features)
- [Architecture](#architecture)
- [Prerequisites](#prerequisites)
- [Quick Start](#quick-start)
- [Usage](#usage)
- [Project Structure](#project-structure)
- [Testing](#testing)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [Community and Support](#community-and-support)
- [Author](#author)

## Overview

This project models a small LV microgrid end-to-end: power-flow simulation, battery state-of-charge dynamics, a Modbus register map, OT attack simulation, and a real-time dashboard. It is designed as a learning and demonstration environment for energy systems, OT security, and applied AI.

Read the full design documents in [`docs/`](docs/superpowers/specs/2026-12-25-microgrid-digital-twin-design.md):

- [System design](docs/superpowers/specs/2026-12-25-microgrid-digital-twin-design.md)
- [Modbus register map](docs/register-map.md)
- [Project workflow](WORKFLOW.md)
- [Implementation plan](docs/superpowers/plans/2026-12-25-microgrid-digital-twin.md)
- [5-minute demo script](docs/demo-script.md)

## Key Features

- Deterministic microgrid simulation with pandapower (power flow + PV/load profiles)
- Time-stepped engine with battery SOC dynamics and invariant checks
- Modbus TCP server/client with a documented register map
- OT attack lab: MITM, DoS, and replay attacks with invariant-based detection
- FastAPI control plane with WebSocket streaming
- Live Next.js + Magic UI dashboard (plus a Streamlit mirror with no build step)
- v0.2 direction: forecasting and ML anomaly detection (Tasks 9-10 in the plan)

## Architecture

```text
PV / loads / battery profiles
        |
        v
  backend/grid  -- pandapower network
        |
        v
  backend/engine -- SOC dynamics + invariants
        |-------------- backend/api (FastAPI + WebSocket)
        |                     |
        v                     v
  backend/ot -- Modbus TCP   frontend (Next.js + Magic UI)
        |
        v
  backend/security -- attack lab + detectors
  backend/ai -- forecasting / anomaly detection (v0.2)
```

## Prerequisites

- Python 3.11+ (pandapower 3.5.6 verified on Python 3.14)
- Node.js 18+ for the Next.js dashboard (optional if you use the Streamlit mirror)

## Quick Start

```powershell
# Backend
python -m pip install pandapower pymodbus pydantic fastapi scikit-learn pandas httpx pytest
python -m pytest -v
uvicorn backend.api.app:app --host 127.0.0.1 --port 8000

# Frontend (Magic UI dashboard)
cd frontend
npm install
npm run dev
```

Then open http://localhost:3000, click **Run**, and try the attack toggles.

Streamlit mirror (same backend, no build step):

```powershell
python -m pip install streamlit
streamlit run streamlit_app.py
```

Then open http://localhost:8501. Controls, forecast, and event log ride the same FastAPI API; the history chart auto-refreshes every 2 seconds.

## Usage

1. Start the backend API.
2. Start a dashboard (Next.js or Streamlit).
3. Press **Run** to start the simulation.
4. Toggle OT attacks (MITM / DoS / replay) to see invariant detectors raise events.
5. Watch the forecast and event log update in real time.

## Project Structure

| Path | Purpose |
|---|---|
| `backend/grid` | pandapower network + PV/load profiles |
| `backend/engine` | time-stepped simulation engine (SOC dynamics) + invariants |
| `backend/ot` | Modbus TCP server/client + register map |
| `backend/security` | MITM / DoS / replay attacks + invariant detectors |
| `backend/api` | FastAPI control plane + WebSocket streaming |
| `backend/ai` | (v0.2) forecasting + ML anomaly detection |
| `backend/tests` | backend test suite (grid, engine, OT, security, API, e2e) |
| `frontend` | Next.js + Magic UI live dashboard |
| `streamlit_app.py` | Streamlit mirror dashboard (same API) |

## Testing

```powershell
python -m pytest backend/ -v     # backend suite (grid, engine, OT, security, API, e2e)
cd frontend
npm run build                    # production build + typecheck
npm run typecheck                # tsc --noEmit
```

## Roadmap

- v0.1.0: deterministic twin (pandapower + Modbus + rule detection + live dashboard) — done
- v0.2.0: AI layer (forecasting + ML anomaly detection) — Tasks 9-10 in the plan
- Next upgrade to clear two PostCSS advisories (GHSA-qx2v-qp2m-jg93, GHSA-6g55-p6wh-862q / GHSA-fxqj-rqcc-2cmp); build-time/dev-only impact, tracked and not blocking for the local-lab demo

## Contributing

Contributions are welcome. To propose a change:

1. Open an issue first to describe the problem and your approach.
2. Fork the repository and create a feature branch.
3. Keep the lab-only safety boundary: OT simulations must stay on loopback with rate caps.
4. Run the backend tests and the frontend build/typecheck before opening a pull request.
5. Update documentation when you change behavior, the register map, or the API.

## Community and Support

- **Questions:** open an issue with the steps to reproduce and your environment.
- **Bugs:** include backend logs, the register map values involved, and which attack toggle was active.
- **Ideas:** open an issue describing the use case first; design changes are tracked in `docs/`.
- Be respectful: this is a learning lab. No abuse, no safety violations, no pointing simulations at real equipment.

## Author

Abdelrahman Shaban — [GitHub](https://github.com/Abdelrahman-0-20) · [Portfolio](https://portfolio-website-red-one-18.vercel.app)
