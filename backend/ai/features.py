import math

from backend.engine.engine import TimestepState

LAGS = [1, 4, 12, 24]
MAX_LAG = max(LAGS)


def build_features(history: list[TimestepState], horizon: int = 12) -> list[list[float]]:
    """Feature row per history index, starting at MAX_LAG.

    Row i corresponds to history index (MAX_LAG + i). Features: calendar
    (hour/day sin-cos) + PV lags + load lags. lag in steps (1 step = 1 sample,
    whatever dt the history uses).
    """
    rows: list[list[float]] = []
    for idx in range(MAX_LAG, len(history)):
        t = history[idx].t_s
        hour_angle = 2 * math.pi * ((t % 86400) / 3600) / 24
        dow = int(t // 86400) % 7
        dow_angle = 2 * math.pi * dow / 7
        row = [
            math.sin(hour_angle),
            math.cos(hour_angle),
            math.sin(dow_angle),
            math.cos(dow_angle),
        ]
        row.extend(history[idx - lag].pv_kw for lag in LAGS)
        row.extend(history[idx - lag].load_kw for lag in LAGS)
        rows.append(row)
    return rows
