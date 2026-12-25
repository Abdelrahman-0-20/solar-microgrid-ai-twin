from backend.engine.engine import TimestepState


def check_invariants(state: TimestepState, expected_soc_pct: float) -> list[str]:
    violations: list[str] = []
    if state.solver_status != "converged":
        violations.append("solver_failed")
    for v in state.voltages_pu.values():
        if not (0.9 <= v <= 1.1):
            violations.append("voltage_out_of_band")
            break
    if not (0.0 <= state.soc_pct <= 100.0):
        violations.append("soc_out_of_range")
    elif abs(state.soc_pct - expected_soc_pct) > 5.0:
        violations.append("soc_mismatch")
    return violations
