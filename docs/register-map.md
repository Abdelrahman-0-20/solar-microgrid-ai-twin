# Modbus Register Map (v1)

Device ID 1, holding registers (FC3), addresses 0–18. Floats are IEEE-754 single
precision encoded big-endian over two registers (high word first).

| Registers | Field | Type | Notes |
|---|---|---|---|
| 0–1 | pv_kw | f32 | PV generation, kW |
| 2–3 | battery_kw | f32 | Battery dispatch, kW (+ charging) |
| 4–5 | soc_pct | f32 | State of charge, % |
| 6–7 | v_slack_pu | f32 | Slack bus voltage |
| 8–9 | v_pv_pu | f32 | PV bus voltage |
| 10–11 | v_battery_pu | f32 | Battery bus voltage |
| 12–13 | v_load_pu | f32 | Load bus voltage |
| 14–15 | losses_kw | f32 | Total line losses, kW |
| 16 | solver_status | u16 | 0 = converged, 1 = failed |
| 17–18 | t_s | u32 | Seconds since engine start |

When the solver fails, voltage registers read 0.0 and `solver_status` is 1.
Fields read by `ModbusTwinClient.read_state`: pv_kw, battery_kw, soc_pct,
v_slack_pu, v_pv_pu, v_battery_pu, v_load_pu, losses_kw, solver_status, t_s.
