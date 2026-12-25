<div align="center">

# Microgrid Digital Twin — Solar + OT Security

**Data & AI Engineer | Energy systems, LLM tooling, sports analytics**

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square) ![pandapower](https://img.shields.io/badge/pandapower-3.5.6-orange?style=flat-square) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square) ![Next.js](https://img.shields.io/badge/Next.js-16-black?style=flat-square)

[Portfolio](https://portfolio-website-red-one-18.vercel.app) • [GitHub](https://github.com/Abdelrahman-0-20) • Cairo, Egypt

</div>

---

A runnable digital twin of a small LV microgrid (solar PV + battery storage + loads) built on **pandapower**, with a Modbus OT layer, a lab for OT attacks with invariant-based detection, and an AI layer (forecasting + anomaly detection) served through a live Magic UI dashboard.

> Lab-only: OT attack simulations run on loopback (`127.0.0.1`) with rate caps. Do not point them at real equipment.

## Design

- [System design](docs/superpowers/specs/2026-12-25-microgrid-digital-twin-design.md)
- [Modbus register map](docs/register-map.md)
- [Project workflow](WORKFLOW.md)
- [Implementation plan](docs/superpowers/plans/2026-12-25-microgrid-digital-twin.md)
- [5-minute demo script](docs/demo-script.md)

## Quick start

```powershell
# Backend (pandapower 3.5.6 verified on Python 3.14)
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

Then open http://localhost:8501. Controls, forecast, and event log ride the same FastAPI API; the history chart auto-refreshes every 2 s.

## Structure

- `backend/grid` — pandapower network + PV/load profiles
- `backend/engine` — time-stepped simulation engine (SOC dynamics) + invariants
- `backend/ot` — Modbus TCP server/client + register map
- `backend/security` — MITM / DoS / replay attacks + invariant detectors
- `backend/api` — FastAPI control plane + WebSocket streaming
- `backend/ai` — (v0.2) forecasting + ML anomaly detection
- `frontend` — Next.js + Magic UI live dashboard

## Tests

```powershell
python -m pytest backend/ -v     # backend suite (grid, engine, OT, security, API, e2e)
cd frontend
npm run build                    # production build + typecheck
npm run typecheck                # tsc --noEmit
```

## Status

- v0.1.0: deterministic twin (pandapower + Modbus + rule detection + live dashboard) ✅
- v0.2.0: AI layer (forecasting + ML anomaly detection) — Tasks 9–10 in the plan

## Known advisories (v0.1.0)

Two PostCSS advisories (GHSA-qx2v-qp2m-jg93, GHSA-6g55-p6wh-862q / GHSA-fxqj-rqcc-2cmp) nested under `next` — build-time/dev-only impact (no remote input controls CSS output). Tracked for a Next upgrade; not blocking for the local-lab demo.

---

<div align="center">

**About the author:** Abdelrahman Shaban — Data & AI Engineer | Energy systems, LLM tooling, sports analytics

[Portfolio](https://portfolio-website-red-one-18.vercel.app) • [GitHub](https://github.com/Abdelrahman-0-20) • Cairo, Egypt

</div>
