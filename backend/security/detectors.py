from pydantic import BaseModel

from backend.engine.engine import TimestepState

SOC_TOLERANCE_PCT = 3.0


class SecurityEvent(BaseModel):
    t_s: float
    attack: str
    invariant: str
    severity: str
    physical_value: float
    observed_value: float
    source: str = "rule"  # "rule" | "ml" — which detector fired


class Detector:
    """Invariant monitor comparing physical truth vs twin-observed state.

    Invariants:
    - missed_read: observed frame absent (DoS signature) -> attack=dos_flood
    - stale_frame: observed t_s not advancing (replay signature) -> replay_stale
    - soc_mismatch: SOC diverges from physics (spoof signature) -> mitm_spoof
    """

    def __init__(self):
        self._last_observed_t: float | None = None
        self._stale_active = False
        self._missed_active = False

    def observe(self, physical: TimestepState, observed: dict | None) -> list[SecurityEvent]:
        events: list[SecurityEvent] = []
        if observed is None:
            if not self._missed_active:
                self._missed_active = True
                events.append(
                    SecurityEvent(
                        t_s=physical.t_s,
                        attack="dos_flood",
                        invariant="missed_read",
                        severity="high",
                        physical_value=physical.soc_pct,
                        observed_value=-1.0,
                    )
                )
            return events
        self._missed_active = False  # fresh frame resets the streak
        obs_t = float(observed.get("t_s", -1.0))
        if self._last_observed_t is None or obs_t > self._last_observed_t:
            self._last_observed_t = obs_t
            self._stale_active = False
        elif not self._stale_active:
            # Frame time stuck while physics advanced -> replay.
            self._stale_active = True
            events.append(
                SecurityEvent(
                    t_s=physical.t_s,
                    attack="replay_stale",
                    invariant="stale_frame",
                    severity="high",
                    physical_value=physical.t_s,
                    observed_value=obs_t,
                )
            )
        obs_soc = float(observed.get("soc_pct", -1.0))
        if abs(obs_soc - physical.soc_pct) > SOC_TOLERANCE_PCT:
            events.append(
                SecurityEvent(
                    t_s=physical.t_s,
                    attack="mitm_spoof",
                    invariant="soc_mismatch",
                    severity="medium",
                    physical_value=physical.soc_pct,
                    observed_value=obs_soc,
                )
            )
        return events


def run_detectors(detectors, physical: TimestepState, observed: dict | None) -> list[SecurityEvent]:
    """Dispatcher: fan a step out to every enabled detector (rule + ML)."""
    events: list[SecurityEvent] = []
    for det in detectors:
        events.extend(det.observe(physical, observed))
    return events
