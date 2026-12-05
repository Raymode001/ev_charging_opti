"""Tests for similarity-weighted scenarios (acn/knn_scenarios.py) and scenario probabilities."""

import numpy as np
import pandas as pd
import pytest

from acn.adaptive import build_scenarios
from acn.controller import adaptive_plan
from acn.forecast import calibrate
from acn.knn_scenarios import KnnScenarios
from acn.slots import ns

TZ = "America/Los_Angeles"
TODAY = pd.Timestamp("2019-06-07 03:00", tz=TZ)  # a Friday


def day_sessions(day: pd.Timestamp, n_cars: int, tag: str) -> list[dict]:
    rows = []
    for j in range(n_cars):
        arr = day + pd.Timedelta(hours=4, minutes=5 * j)  # 07:00 onward
        rows.append({"sessionID": f"{tag}{j}", "userID": f"u{j}", "connectionTime": arr,
                     "disconnectTime": arr + pd.Timedelta(hours=8),
                     "requestedDeparture_first": arr + pd.Timedelta(hours=8),
                     "kWhRequested_first": 20.0, "kWhDelivered": 12.0,
                     "avg_kw_charging": 5.0, "charging_h": 2.4, "p_hat": 5.0})
    return rows


@pytest.fixture
def history():
    """Past 8 weeks of weekdays; Fridays alternate quiet (5 cars) and busy (20 cars)."""
    rows = []
    for back in range(1, 57):
        d = TODAY - pd.DateOffset(days=back)
        if d.dayofweek >= 5:
            continue
        quiet = d.dayofweek == 4 and (back // 7) % 2 == 1
        rows += day_sessions(d, 5 if quiet else 20, f"d{back}_")
    return pd.DataFrame(rows)


def at(hours: float) -> int:
    return ns(pd.Series([TODAY + pd.Timedelta(hours=hours)]))[0]


def test_same_days_as_plain_adaptive(history):
    cal = calibrate(history, TODAY)
    sel = KnnScenarios(history, pd.DataFrame(day_sessions(TODAY, 5, "t")), TODAY, cal, "p_hat")
    plain = build_scenarios(history, TODAY, 4, "p_hat")
    assert len(sel(at(1))) == len(plain) == 4
    for (sc, _), ref in zip(sel(at(1)), plain, strict=True):
        np.testing.assert_array_equal(sc.arrive, ref.arrive)
        np.testing.assert_array_equal(sc.energy, ref.energy)


def test_equal_weights_before_any_arrival(history):
    cal = calibrate(history, TODAY)
    sel = KnnScenarios(history, pd.DataFrame(day_sessions(TODAY, 5, "t")), TODAY, cal, "p_hat")
    assert sel.weights(at(1)) == pytest.approx([0.25] * 4)  # 04:00: nobody has arrived


def test_quiet_morning_favours_quiet_fridays(history):
    cal = calibrate(history, TODAY)
    sel = KnnScenarios(history, pd.DataFrame(day_sessions(TODAY, 5, "t")), TODAY, cal, "p_hat")
    w = sel.weights(at(9))  # noon: today has 5 cars, like the quiet Fridays
    quiet = np.array([len(d.arrive) == 5 for d in sel.days])
    assert quiet.any() and (~quiet).any()
    assert w[quiet].min() > w[~quiet].max()
    assert w.sum() == pytest.approx(1.0)


def test_only_past_days(history):
    cal = calibrate(history, TODAY)
    future = pd.DataFrame(day_sessions(TODAY + pd.DateOffset(weeks=1), 50, "f"))
    sel = KnnScenarios(pd.concat([history, future]), pd.DataFrame(day_sessions(TODAY, 20, "t")),
                       TODAY, cal, "p_hat")
    assert all(w >= 1 for w in sel.weeks_back)


def test_equal_probabilities_reproduce_default_adaptive_plan():
    rng = np.random.default_rng(0)
    a = (rng.random((3, 8)) > 0.3).astype(float)
    rem, p = np.array([2.0, 1.5, 1.0]), np.full(3, 4.0)
    scen = [(np.ones((2, 8)), np.array([1.0, 2.0]), np.full(2, 4.0)),
            (np.ones((1, 8)), np.array([3.0]), np.full(1, 4.0))]
    base = adaptive_plan(a, rem, p, 0.25, 0.0, 1, scen)
    same = adaptive_plan(a, rem, p, 0.25, 0.0, 1, [s + (7.0,) for s in scen])  # equal, unnormalized
    np.testing.assert_allclose(base, same, atol=1e-9)
