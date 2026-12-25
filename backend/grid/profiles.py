import math

import numpy as np


def _hour(t_s: float) -> float:
    return (t_s % 86400.0) / 3600.0


def solar_output_kw(t_s: float, capacity_kw: float, seed: int) -> float:
    hour = _hour(t_s)
    if hour < 6.0 or hour >= 20.0:
        return 0.0
    # Bell curve, peak at 13:00, amplitude 1.0 at peak.
    bell = math.exp(-((hour - 13.0) ** 2) / (2 * 3.0 ** 2))
    # Cloud noise: deterministic per 15-minute bucket, +/- 25% of bell.
    bucket = int(t_s // 900.0)
    rng = np.random.default_rng((seed + bucket) % (2**63 - 1))
    noise = float(rng.uniform(-0.25, 0.25))
    value = bell * (1.0 + noise)
    value = max(0.0, min(capacity_kw, value * capacity_kw))
    return round(value, 4)


def load_demand_kw(t_s: float, base_kw: float, seed: int) -> float:
    hour = _hour(t_s)
    morning = _gauss(hour, 8.0, 1.2) * 0.8
    evening = _gauss(hour, 19.0, 1.4) * 0.9
    night_dip = _gauss(hour, 2.0, 1.5) * 0.35
    shape = 1.0 + morning + evening - night_dip
    bucket = int(t_s // 900.0)
    rng = np.random.default_rng((seed + bucket) % (2**63 - 1))
    noise = float(rng.uniform(-0.08, 0.08))
    value = base_kw * shape * (1.0 + noise)
    return round(max(0.0, value), 4)


def _gauss(x: float, mu: float, sigma: float) -> float:
    return math.exp(-((x - mu) ** 2) / (2 * sigma**2))
