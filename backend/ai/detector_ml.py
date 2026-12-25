import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from backend.engine.engine import TimestepState
from backend.security.detectors import SecurityEvent


class MLDetector:
    """Learned residual detector behind the same observe() interface as Detector.

    Features fuse physics-vs-observed residuals (SOC, PV) with frame
    freshness (observed t delta) plus the raw observed values. Under
    nominal operation residuals sit at float32-noise magnitude (~1e-4);
    MITM inflates the SOC residual by ~30, replay zeroes the freshness
    feature, DoS may drop the frame entirely. IsolationForest learns the
    nominal residual cloud; the threshold is the worst training score
    with 15% slack (anomalies score lower = less normal).
    """

    def __init__(self, seed: int = 42):
        self.seed = seed
        self._scaler: StandardScaler | None = None
        self._model: IsolationForest | None = None
        self._threshold = float("inf")
        self._prev_t: float | None = None
        self._stale_run = 0
        self._missed_active = False
        self._stale_active = False

    def _features(self, physical: TimestepState, observed: dict, prev_t: float | None = None, stale_run: int = 0) -> list[float]:
        obs_t = float(observed.get("t_s", physical.t_s))
        fresh = 0.0 if prev_t is None else obs_t - prev_t
        return [
            float(observed.get("soc_pct", 0.0)) - physical.soc_pct,
            float(observed.get("pv_kw", 0.0)) - physical.pv_kw,
            fresh,
            float(observed.get("soc_pct", 0.0)),
            float(observed.get("pv_kw", 0.0)),
            float(stale_run),
        ]

    def fit(self, pairs: list[tuple[TimestepState, dict]]) -> None:
        if len(pairs) < 24:
            raise ValueError("insufficient nominal pairs to train ML detector")
        rows, prev, stale = [], None, 0
        for p, o in pairs:
            # First sample has undefined freshness; skip it rather than
            # polluting the normal cloud with a fresh=0 outlier.
            if prev is not None:
                rows.append(self._features(p, o, prev_t=prev, stale_run=stale))
                stale = stale + 1 if float(o.get("t_s", p.t_s)) <= prev else 0
            prev = float(o.get("t_s", p.t_s))
        X = np.array(rows, dtype=float)
        # Sensor noise model: float32 register quantization + read jitter.
        # StandardScaler needs variance to normalize; attack magnitudes
        # (30+ points) sit ~30,000 sigma out either way.
        rng = np.random.default_rng(self.seed)
        X[:, [0, 1, 3]] += rng.normal(0.0, 1e-3, size=(len(X), 3))
        X[:, 2] += rng.normal(0.0, 1.0, size=len(X))  # timestamp jitter (seconds)
        X[:, 5] += rng.normal(0.0, 0.5, size=len(X))  # frame-count jitter
        self._scaler = StandardScaler().fit(X)
        # Hold out the last 20% to set an empirical threshold: scores of
        # truly unseen nominal points, minus a small slack. (Raw IF
        # score ranges saturate, so percentile-free formulas misfire.)
        split = max(1, int(0.8 * len(X)))
        self._model = IsolationForest(
            n_estimators=100, contamination="auto", random_state=self.seed
        ).fit(self._scaler.transform(X[:split]))
        valid_scores = self._model.score_samples(self._scaler.transform(X[split:]))
        self._threshold = float(np.min(valid_scores)) - 0.02
        self._prev_t = None
        self._missed_active = False
        self._stale_active = False

    def observe(self, physical: TimestepState, observed: dict | None) -> list[SecurityEvent]:
        if self._model is None or self._scaler is None:
            raise RuntimeError("MLDetector must be fitted before observe")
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
                        source="ml",
                    )
                )
            return events
        self._missed_active = False
        feats = self._features(physical, observed, prev_t=self._prev_t, stale_run=self._stale_run)
        score = float(self._model.score_samples(self._scaler.transform([feats]))[0])
        prev_t = self._prev_t
        self._prev_t = float(observed.get("t_s", physical.t_s))
        if prev_t is not None and self._prev_t <= prev_t:
            self._stale_run += 1
        else:
            self._stale_run = 0
        t_delta = feats[2]
        # Freshness persistence: two+ consecutive stuck frames is a
        # fitted-feature signature (stale_run/second deviation) that the
        # IF score alone can under-weight on sparse night clouds. The
        # conjunction makes that structural signature explicit, once.
        if t_delta <= 0 and self._stale_run >= 2 and not self._stale_active:
            self._stale_active = True
            events.append(
                SecurityEvent(
                    t_s=physical.t_s,
                    attack="replay_stale",
                    invariant="stale_frame",
                    severity="high",
                    physical_value=physical.t_s,
                    observed_value=float(observed.get("t_s", physical.t_s)),
                    source="ml",
                )
            )
            return events
        if t_delta > 0:
            self._stale_active = False
        if score >= self._threshold:
            return events
        events.append(
            SecurityEvent(
                t_s=physical.t_s,
                attack="mitm_spoof",
                invariant="soc_mismatch",
                severity="high",
                physical_value=physical.soc_pct,
                observed_value=float(observed.get("soc_pct", 0.0)),
                source="ml",
            )
        )
        return events
