# Threat Model: Microgrid Digital Twin (v0.1.0)

**Date:** 2026-12-25 | **Author:** Security Architect review

## System + data

Local lab only: Next.js dashboard (:3000) ←→ FastAPI (:8000) ←→ Modbus TCP server (:5020, loopback, ephemeral port). **No PII, no credentials, no network exposure by design.** Attacker model: malicious code already running in the analyst's browser (e.g. a web page opened during the demo) or on the same host.

## Trust boundaries

| Boundary | From → To | Controls | Residual risk |
|---|---|---|---|
| Browser → Next.js | analyst → app | CSP, X-Frame-Options DENY, nosniff, Referrer-Policy | Low |
| Browser → FastAPI | dashboard → backend | CORS allowlist (localhost:3000 only) | Low |
| Browser → WS | dashboard → stream | Origin check (CSWSH) + 1008 reject | Low |
| FastAPI → Modbus | engine → server | loopback-only, ephemeral port | Low |
| Attack tools → twin | lab harness → same stack | loopback-only, rate caps | Intended attack surface (documented) |

## STRIDE (top findings)

| Threat | Component | Risk | Mitigation |
|---|---|---|---|
| Spoofing (CSWSH) | WS `/ws` | Med | Origin allowlist, reject 1008 |
| DoS (compute) | `POST /simulate/step` | Med | Non-blocking step lock → 429; event-loop bounded |
| DoS (saturation) | Modbus server | Med | Lab-only floods, capped at 105 conns, loopback |
| Tampering | Attack endpoints | Med | Authenticated? No — intended lab control plane, loopback-only, documented |
| Info disclosure | Errors | Low | Generic UI messages, console-only details, no stack traces to API clients |
| Supply chain | npm postcss ×2 | Low | Build-time only, accepted + tracked (README) |

## Attack surface inventory

- **External**: REST (7 routes) + WS; only CORS/Origin-gated localhost surfaces.
- **Internal**: Modbus registers; simulation engine; forecaster/detector (ML layer reads only).
- **Data**: no persistence, no files, no secrets (grep-verified).
- **CI**: none yet (no runner) — recommended next: pytest + build + Semgrep.

## Out of scope (v1 false positives to admit)

No authN/authZ (loopback lab), no request body validation (no request bodies), model poisoning (v0.2 note), container escape (no containers).
