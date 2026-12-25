# 5-minute demo script — Microgrid Digital Twin (v0.1.0)

## 0:00 — Setup (prerequisites)

```powershell
# Backend (pandapower 3.5.6 verified on Python 3.14)
python -m pip install pandapower pymodbus pydantic fastapi scikit-learn pandas httpx pytest
uvicorn backend.api.app:app --host 127.0.0.1 --port 8000

# Frontend (second terminal)
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. Dashboard shows "Twin in sync", with an empty event log and zero-state diagram (voltages `—` until the first step).

## 0:30 — Nominal twin run

1. Click **Run** (rainbow button). Say: *"Each step advances the simulation by 60 simulated seconds; the backend runs a pandapower power flow every step and streams the result over WebSocket."*
2. Point at the single-line diagram: PV kW ramping toward midday, SOC rising with charge-only dispatch, voltages staying in the 0.9–1.1 p.u. band. The chart draws PV + SOC + voltage live. Point out: *"Every number here is from an actual pandapower solve, not mock data."*
3. Click **Pause**.

## 2:00 — Inject a MITM attack

1. Click **Start MITM spoof**. Say: *"This emulates an attacker proxy rewriting Modbus holding registers on the wire — the physical grid says SOC is 51%, the twin is told 81%."*
2. Click **Step** a few times.
3. The event log fires `mitm_spoof · soc_mismatch`, and the badge flips to **"Twin diverges from physics"**. Point at the physical-vs-observed values in the log entry.

## 3:30 — Detection mechanism

Explain the invariant: *"The detector compares what the physical model says (e.g. integrated charge) against what the twin observes through Modbus. Divergence beyond 3% SOC = spoof signature. Same interface, different invariants, catch the replay and DoS vectors too — try Replay stale next: observed time freezes."*
Optionally: start **DoS flood** briefly, show the stream stalling and `missed_read` firing, then stop it.

## 4:30 — Stop & resync

1. Click **Stop MITM spoof** (or Stop DoS/Replay) → the badge returns to **"Twin in sync"** and the log goes quiet. Say: *"No events after the attack stops — the detector has zero false positives on a clean run, verified today over 200 nominal steps."*
2. Click **Run** to close with the twin streaming.

## 4:50 — Close

1. *"What you saw: physics (pandapower) → OT protocol (Modbus) → detector (invariants) → dashboard (live). The v0.2 AI layer replaces rules with learned models — same `observe()` interface, so detection gets smarter without touching the twin."*
2. Hand the repo: github.com/Abdelrahman-0-20/solar-microgrid-ai-twin

## If something goes wrong live

- Backend unreachable alert → check uvicorn is running on :8000 (terminal 1).
- WebSocket stale / frozen badge → refresh the dashboard page; the WS client auto-reconnects and the backend sends a catch-up snapshot.
- DoS left the server saturated → restart the backend (`Ctrl+C`, re-run uvicorn) and refresh the dashboard.
