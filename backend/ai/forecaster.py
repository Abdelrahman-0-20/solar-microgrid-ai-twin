from typing import Sequence

import numpy as np
from pydantic import BaseModel
from sklearn.ensemble import HistGradientBoostingRegressor

from backend.ai.features import MAX_LAG, build_features
from backend.engine.engine import TimestepState


class Forecast(BaseModel):
    horizon_steps: int
    pv_kw: list[float]
    load_kw: list[float]
    trained_on_steps: int
    mae_pv_kw: float
    mae_load_kw: float
    pv_baseline_mae_kw: float
    load_baseline_mae_kw: float


def persistence_mae(history: Sequence[TimestepState], truth: Sequence[TimestepState]) -> tuple[float, float]:
    """Naive baseline: repeat the last known value for every future step."""
    if not history or not truth:
        raise ValueError("persistence_mae needs history and truth")
    last_pv, last_load = history[-1].pv_kw, history[-1].load_kw
    pv = sum(abs(last_pv - s.pv_kw) for s in truth) / len(truth)
    ld = sum(abs(last_load - s.load_kw) for s in truth) / len(truth)
    return pv, ld


class Forecaster:
    """Direct multi-horizon forecasting: one HistGBR per channel, horizon as feature.

    Metrics are honest: fit() scores on an internal chronological holdout
    (last 20%) before any refit on the full history.
    """

    def __init__(self, horizon: int = 12, seed: int = 42):
        self.horizon = horizon
        self.seed = seed
        self._pv: HistGradientBoostingRegressor | None = None
        self._ld: HistGradientBoostingRegressor | None = None
        self.mae_pv_kw = 0.0
        self.mae_load_kw = 0.0
        self.baseline_pv = 0.0
        self.baseline_load = 0.0
        self.trained_on_steps = 0

    def _dataset(self, history: list[TimestepState]):
        rows = build_features(history, self.horizon)
        # Row i == history index (MAX_LAG + i); target at index MAX_LAG + i + h.
        X, y_pv, y_load = [], [], []
        for i, row in enumerate(rows):
            for h in range(1, self.horizon + 1):
                idx = MAX_LAG + i + h
                if idx >= len(history):
                    break
                X.append([*row, float(h)])
                y_pv.append(history[idx].pv_kw)
                y_load.append(history[idx].load_kw)
        return np.array(X, dtype=float), np.array(y_pv), np.array(y_load)

    def fit(self, history: list[TimestepState]) -> None:
        if len(history) < MAX_LAG + self.horizon + 24:
            raise ValueError("insufficient history to train forecaster")
        X, y_pv, y_load = self._dataset(history)
        split = max(1, int(0.8 * len(X)))
        Xtr, Xte = X[:split], X[split:]
        pv = HistGradientBoostingRegressor(random_state=self.seed, max_iter=200)
        ld = HistGradientBoostingRegressor(random_state=self.seed, max_iter=200)
        tmp_pv, tmp_ld = pv.fit(Xtr, y_pv[:split]), ld.fit(Xtr, y_load[:split])
        self.mae_pv_kw = float(np.mean(np.abs(tmp_pv.predict(Xte) - y_pv[split:])))
        self.mae_load_kw = float(np.mean(np.abs(tmp_ld.predict(Xte) - y_load[split:])))
        # Persistence baseline on the same 12-step-ahead task: assume
        # yesterday's same-position value (origin 12 steps back).
        origin = history[len(history) - 13]
        self.baseline_pv, self.baseline_load = persistence_mae([origin], history[-12:])
        self._pv = pv.fit(X, y_pv)
        self._ld = ld.fit(X, y_load)
        self.trained_on_steps = len(history)

    def predict(self, history: list[TimestepState]) -> Forecast:
        if self._pv is None or self._ld is None:
            raise RuntimeError("forecaster must be fitted before predict")
        if len(history) <= MAX_LAG:
            raise ValueError("insufficient history to predict")
        rows = build_features(history, self.horizon)
        last = rows[-1]
        X = np.array([[*last, float(h)] for h in range(1, self.horizon + 1)], dtype=float)
        pv = [round(float(v), 4) for v in self._pv.predict(X)]
        ld = [round(float(v), 4) for v in self._ld.predict(X)]
        return Forecast(
            horizon_steps=self.horizon,
            pv_kw=pv,
            load_kw=ld,
            trained_on_steps=self.trained_on_steps,
            mae_pv_kw=self.mae_pv_kw,
            mae_load_kw=self.mae_load_kw,
            pv_baseline_mae_kw=self.baseline_pv,
            load_baseline_mae_kw=self.baseline_load,
        )
