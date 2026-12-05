"""Day-ahead policy: commit to a site power cap at 03:00, then share it in real time.

Stage 1 (here-and-now, before any car arrives): choose today's cap C from the K most recent
same weekdays (past data only), either
    two-stage  min_C  c*C + lam * mean_s U_s(C)   (U_s = least unmet energy on past day s under C,
                                                  stochastic.StageTwo; same model as the monthly cap)
    robust     C = max_s (optimal peak of past day s)   (cover the worst recent day)
Stage 2 (recourse, real time): equal sharing of C among cars present and still charging. It needs
no forecasts: a car stops when full and charging stops when it leaves.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from acn.models import min_peak
from acn.slots import Instance, build_instance, day_starts
from acn.stochastic import StageTwo


def past_same_weekdays(sessions: pd.DataFrame, site: str, today_start: pd.Timestamp, k: int,
                       rate_col: str | None, max_weeks: int = 8,
                       rate_fn=None) -> list[tuple[pd.Timestamp, Instance]]:
    """The k most recent same weekdays with sessions. rate_fn(day_start) -> per-session rates (kW)
    lets each past day use rates estimated only from data before that day (causal)."""
    out = []
    for w in range(1, max_weeks + 1):
        if len(out) == k:
            break
        day = (today_start - pd.DateOffset(weeks=w)).tz_localize(None).normalize()
        s, e = day_starts(day, day + pd.Timedelta(days=1))
        if rate_fn is not None:
            inst = build_instance(sessions.assign(_rate=rate_fn(s)), site, s, e, rate_col="_rate")
        else:
            inst = build_instance(sessions, site, s, e, rate_col=rate_col)
        if inst.n:
            out.append((s, inst))
    return out


class CapPlanner:
    """Chooses day-ahead caps; caches each past day's optimal peak and unmet-vs-cap curve."""

    def __init__(self, c: float, lam: float, step_kw: float = 1.0):
        self.c, self.lam, self.step = c, lam, step_kw
        self._peak: dict = {}
        self._curve: dict = {}

    def _day(self, key, inst: Instance) -> tuple[float, np.ndarray]:
        if key not in self._peak:
            pk = float(min_peak(inst).R.sum(0).max())
            grid = np.arange(0, np.ceil(pk) + self.step, self.step)
            st = StageTwo(inst)
            self._peak[key] = pk
            self._curve[key] = np.array([st.unmet(g) if g < pk - 1e-9 else 0.0 for g in grid])
        return self._peak[key], self._curve[key]

    def caps(self, past: list[tuple[pd.Timestamp, Instance]]) -> dict[str, float]:
        if not past:
            return {"two_stage": np.nan, "robust": np.nan}
        peaks, curves = zip(*(self._day(key, inst) for key, inst in past), strict=True)
        width = max(len(cv) for cv in curves)
        U = np.vstack([np.pad(cv, (0, width - len(cv))) for cv in curves])  # 0 beyond a day's peak
        grid = np.arange(width) * self.step
        cost = self.c * grid + self.lam * U.mean(axis=0)
        return {"two_stage": float(grid[int(cost.argmin())]), "robust": float(max(peaks))}
