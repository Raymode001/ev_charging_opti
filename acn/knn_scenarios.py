"""Similarity-weighted scenarios for the adaptive MPC.

The plain adaptive MPC uses the 4 most recent same weekdays (acn/adaptive.build_scenarios), each
with probability 1/4. Here the **days are exactly the same**; only their probabilities change, and
they are recomputed at every re-plan from how much each day resembles today *so far*:

  1. Describe "the day so far" with three numbers, using only what is known at plug-in, for
     today and for each of the 4 days up to the same clock time:
         cars arrived so far | total energy they requested | their average stated stay (hours)
     (requested energy falls back to the historical no-app mean; stated stay to the median stay
     for that arrival hour; both from forecast.Calibration, i.e. past data only).
  2. Scale each number by its spread across the 4 days (at least 10% of its mean, so near-equal
     days do not blow up small differences) and take the Euclidean distance d_s to today.
  3. Probability of day s  proportional to  exp(-d_s^2 / (2 h^2)),  h = median of the 4 distances
     (a Gaussian kernel). Before any car has arrived all distances are 0: equal probabilities,
     i.e. exactly the plain adaptive MPC.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from acn.adaptive import Scenario
from acn.forecast import Calibration
from acn.slots import ns

K = 4
MAX_WEEKS_BACK = 8  # as adaptive.build_scenarios: skip weeks with no sessions (holidays)


class _Day:
    """One day's sessions on today's clock, plus the per-car numbers used for similarity."""

    def __init__(self, d: pd.DataFrame, shift: pd.DateOffset | None, cal: Calibration, rate_col: str | None):
        conn = d["connectionTime"] + shift if shift is not None else d["connectionTime"]
        self.arrive = ns(conn)
        req = d["kWhRequested_first"].to_numpy(float)
        self.req = np.where(np.isfinite(req) & (req > 0), req, cal.noapp_mean)
        hour = d["connectionTime"].dt.hour
        fallback = (hour.map(cal.med_dwell_by_hour).fillna(cal.med_dwell_by_hour.median())
                    .dt.total_seconds().to_numpy() / 3600)
        stated = ((d["requestedDeparture_first"] - d["connectionTime"]).dt.total_seconds() / 3600).to_numpy()
        self.stay = np.where(np.isfinite(stated), stated, fallback)
        self.scenario = None
        if shift is not None:
            self.scenario = Scenario(self.arrive, ns(d["disconnectTime"] + shift),
                                     d["kWhDelivered"].to_numpy(float), d[rate_col].to_numpy(float))

    def features(self, tau: int) -> np.ndarray:
        m = self.arrive < tau
        n = int(m.sum())
        return np.array([n, self.req[m].sum(), self.stay[m].mean() if n else 0.0])


class KnnScenarios:
    """Callable for controller.run(scenario_fn=...): returns [(Scenario, probability), ...]."""

    def __init__(self, sessions: pd.DataFrame, today: pd.DataFrame, today_start: pd.Timestamp,
                 cal: Calibration, rate_col: str, k: int = K, max_weeks_back: int = MAX_WEEKS_BACK):
        self.today = _Day(today, None, cal, None)
        self.days, self.weeks_back = [], []
        for w in range(1, max_weeks_back + 1):  # same selection as adaptive.build_scenarios
            if len(self.days) == k:
                break
            start = today_start - pd.DateOffset(weeks=w)  # wall-clock shift: DST-safe
            end = start + pd.DateOffset(days=1)
            d = sessions[(sessions["connectionTime"] >= start) & (sessions["disconnectTime"] <= end)]
            if d.empty:
                continue
            self.days.append(_Day(d, pd.DateOffset(weeks=w), cal, rate_col))
            self.weeks_back.append(w)

    def weights(self, tau: int) -> np.ndarray:
        F = np.array([day.features(tau) for day in self.days])
        scale = np.maximum(F.std(axis=0), 0.1 * np.abs(F.mean(axis=0)))
        scale = np.where(scale > 1e-9, scale, np.inf)  # a number equal on every day carries no information
        dist = np.sqrt((((F - self.today.features(tau)) / scale) ** 2).sum(axis=1))
        h = np.median(dist)
        w = np.exp(-dist**2 / (2 * h**2)) if h > 0 else np.ones(len(dist))
        return w / w.sum()

    def __call__(self, tau: int) -> list[tuple[Scenario, float]]:
        if not self.days:
            return []
        return [(day.scenario, float(w)) for day, w in zip(self.days, self.weights(tau), strict=True)]
