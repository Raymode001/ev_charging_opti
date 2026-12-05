"""Tests for the robust departure estimator and the adaptive (scenario) MPC."""

import numpy as np
import pandas as pd
import pytest

from acn.adaptive import Scenario, simulate_adaptive
from acn.metrics import evaluate
from acn.online import (
    MIN_USER_SESSIONS,
    departure_estimates,
    driver_error_stats,
    simulate,
)
from acn.slots import Instance, ns

TZ = "America/Los_Angeles"
START = pd.Timestamp("2019-06-03 03:00", tz=TZ)


def toy(avail, energy, p_max=4.0) -> Instance:
    avail = np.asarray(avail, float)
    slots = pd.date_range(START, periods=avail.shape[1], freq="15min")
    e = np.asarray(energy, float)
    return Instance("toy", slots, 0.25, np.arange(len(e)), e, e, avail, p_max,
                    np.zeros(avail.shape[1], int))


def slot_ns(inst, i, end=False):
    t = inst.slot_starts[i] + (pd.Timedelta(minutes=15) if end else pd.Timedelta(0))
    return ns(pd.Series([t]))[0]


# ---------- robust estimator ----------

def sessions_frame(errors_by_user: dict) -> pd.DataFrame:
    rows, k = [], 0
    t0 = pd.Timestamp("2019-06-03 08:00", tz=TZ)
    for user, errs in errors_by_user.items():
        for e in errs:
            stated = t0 + pd.Timedelta(hours=8)
            rows.append({"sessionID": f"s{k}", "userID": user, "connectionTime": t0,
                         "requestedDeparture_first": stated,
                         "disconnectTime": stated + pd.Timedelta(hours=e)})
            k += 1
    return pd.DataFrame(rows)


def test_driver_error_stats_uses_own_history_or_site():
    own = [1.0, 2.0, 3.0, 2.0, 2.0]  # mean 2, std 0.707
    df = sessions_frame({"a": own, "b": [-1.0]})  # b has too few sessions
    st = driver_error_stats(df).set_index(df["userID"])
    assert len(own) >= MIN_USER_SESSIONS
    assert st.loc["a", "mu_h"].iloc[0] == pytest.approx(2.0)
    assert st.loc["a", "sigma_h"].iloc[0] == pytest.approx(np.std(own, ddof=1))
    site = np.array(own + [-1.0])
    assert st.loc["b", "mu_h"] == pytest.approx(site.mean())


def test_robust_estimate_is_mu_minus_gamma_sigma():
    own = [1.0, 2.0, 3.0, 2.0, 2.0]
    df = sessions_frame({"a": own})
    stated = df["requestedDeparture_first"].iloc[0]
    sigma = np.std(own, ddof=1)
    for g in (0.0, 1.0, 2.0):
        est = departure_estimates(df, f"robust_g{g:g}").iloc[0]
        assert (est - stated) / pd.Timedelta(hours=1) == pytest.approx(2.0 - g * sigma)


# ---------- adaptive MPC ----------

def wave_instance():
    """Car 0 present all 8 slots (needs 4 kWh). Cars 1-3 arrive at slot 4, need 1 kWh each,
    and can only charge in slots 4-5 (they leave at the end of slot 5)."""
    inst = toy([[1] * 8, [0] * 4 + [1, 1, 0, 0], [0] * 4 + [1, 1, 0, 0], [0] * 4 + [1, 1, 0, 0]],
               [4.0, 1.0, 1.0, 1.0])
    arrive = np.array([slot_ns(inst, 0)] + [slot_ns(inst, 4)] * 3)
    depart = np.array([slot_ns(inst, 7, end=True)] + [slot_ns(inst, 5, end=True)] * 3)
    return inst, arrive, depart


def test_adaptive_anticipates_wave_and_lowers_peak():
    inst, arrive, depart = wave_instance()
    est = depart.astype(float)
    det = simulate(inst, arrive, depart, est)
    # A scenario that exactly foresees the wave (same arrivals as reality).
    sc = Scenario(arrive[1:], depart[1:], inst.energy[1:], inst.p_max[1:])
    ada = simulate_adaptive(inst, arrive, depart, est, [sc])
    assert ada.unmet.sum() == pytest.approx(0.0, abs=1e-6)
    assert det.unmet.sum() == pytest.approx(0.0, abs=1e-6)
    p_det, p_ada = det.R.sum(0).max(), ada.R.sum(0).max()
    # Optimal: car 0 charges 4 kWh in the 6 non-wave slots -> 2.67 kW; wave needs 6 kW.
    # Foresight lets car 0 stay out of slots 4-5, so the peak is the wave's 6 kW.
    assert p_ada == pytest.approx(6.0, abs=1e-4)
    assert p_ada <= p_det + 1e-6


def test_adaptive_without_future_cars_matches_deterministic():
    inst, arrive, depart = wave_instance()
    est = depart.astype(float)
    empty = Scenario(np.array([], np.int64), np.array([], np.int64), np.zeros(0), np.zeros(0))
    det = simulate(inst, arrive, depart, est)
    ada = simulate_adaptive(inst, arrive, depart, est, [empty, empty])
    assert ada.R.sum(0).max() == pytest.approx(det.R.sum(0).max(), abs=1e-4)


def test_adaptive_respects_physics():
    inst, arrive, depart = wave_instance()
    sc = Scenario(arrive[1:], depart[1:], inst.energy[1:], inst.p_max[1:])
    res = simulate_adaptive(inst, arrive, depart, depart.astype(float), [sc, sc])
    ev = evaluate(inst, res.R)
    assert ev["over_rate_or_absent"] == 0 and ev["neg_rate"] == 0
