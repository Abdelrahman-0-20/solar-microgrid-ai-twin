# Microgrid Digital Twin

A runnable digital twin of a small LV microgrid (solar PV + battery storage + loads) built on **pandapower**, with a Modbus OT layer, a lab for OT attacks with detection, and an AI layer (forecasting + anomaly detection) served through a live Magic UI dashboard.

> Lab-only: OT attack simulations run on loopback (`127.0.0.1`) with rate caps. Do not point them at real equipment.

## Design

- [System design](docs/superpowers/specs/2026-12-25-microgrid-digital-twin-design.md)
- [Project workflow](WORKFLOW.md)
- [Implementation plan](docs/superpowers/plans/2026-12-25-microgrid-digital-twin.md)

## Quick start (filled in as phases land)

```powershell
# Backend (pandapower 3.5.6 verified on Python 3.14 — Task 1 de-risk)
python -m pip install pandapower pymodbus pydantic fastapi scikit-learn pandas httpx pytest
python -m pytest -v
uvicorn backend.api.app:app --host 127.0.0.1 --port 8000

# Frontend (Magic UI dashboard)
cd frontend
npm install
npm run dev
```

## Status

- v0.1.0: deterministic twin (pandapower + Modbus + rule detection + dashboard)
- v0.2.0: AI layer (forecasting + ML anomaly detection)
