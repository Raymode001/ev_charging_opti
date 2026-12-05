"""Tests for forecasts, the unified controller (cadence, energy uncertainty) and the day-ahead cap."""

import numpy as np
import pandas as pd
import pytest

from acn.adaptive import Scenario
from acn.controller import adaptive_plan, mpc_plan, run
from acn.day_ahead import CapPlanner
from acn.forecast import calibrate, car_forecasts
from acn.metrics import evaluate
from acn.online import simulate
from acn.slots import Instance, ns

TZ = "America/Los_Angeles"
START = pd.Timestamp("2019-06-03 03:00", tz=TZ)


def toy(avail, energy, p_max=4.0) -> Instance:
    avail = np.asarray(avail, float)
    slots = pd.date_range(START, periods=avail.shape[1], freq="15min")
    e = np.asarray(energy, float)
    return Instance("toy", slots, 0.25, np.arange(len(e)), e, e, avail, p_max, np.zeros(avail.shape[1], int))


def edge(inst, i, end=False):
    return ns(pd.Series([inst.slot_starts[i] + pd.Timedelta(minutes=15 if end else 0)]))[0]


def two_cars():
    inst = toy([[1] * 8, [0, 0, 1, 1, 1, 1, 1, 1]], [3.0, 2.0])
    a = np.array([edge(inst, 0), edge(inst, 2)])
    d = np.array([edge(inst, 7, True), edge(inst, 7, True)])
    return inst, a, d


# ---------- controller ----------

def test_matches_old_simulator_when_everything_known_every_slot():
    inst, a, d = two_cars()
    new = run(inst, a, d, d.astype(float), inst.energy, inst.energy, k=1, planner=mpc_plan)
    old = simulate(inst, a, d, d.astype(float))
    np.testing.assert_allclose(new.R, old.R, atol=1e-6)
    assert new.unmet.sum() == pytest.approx(0.0, abs=1e-6)


def test_hourly_cadence_makes_late_arrivals_wait():
    inst, a, d = two_cars()  # car 1 arrives at slot 2, inside the first hour block (slots 0-3)
    res = run(inst, a, d, d.astype(float), inst.energy, inst.energy, k=4, planner=mpc_plan)
    assert np.all(res.R[1, :4] == 0)            # waits for the re-plan at slot 4
    assert res.R[1, 4:].sum() > 0
    assert res.n_solves == 2


def test_underestimated_energy_spread_thin_is_learned_too_late():
    # A peak-minimizer spreads the forecast (2 kWh) over the whole stay, so the car reaches the
    # forecast only at the end: learning comes too late. Planning to the upper estimate fixes it.
    inst = toy([[1] * 8], [4.0])
    a, d = np.array([edge(inst, 0)]), np.array([edge(inst, 7, True)])
    det = run(inst, a, d, d.astype(float), np.array([2.0]), np.array([4.0]), k=1, planner=mpc_plan)
    rob = run(inst, a, d, d.astype(float), np.array([4.0]), np.array([4.0]), k=1, planner=mpc_plan)
    assert det.unmet.sum() > 1.0
    assert rob.unmet.sum() == pytest.approx(0.0, abs=1e-6)


def test_energy_learning_helps_when_there_is_slack():
    # Car 0 sets a 4 kW peak in slots 0-1. Car 1 (true 3 kWh, forecast 1) then charges early at no
    # extra peak, reaches its forecast with time left, and the raised target is delivered.
    inst = toy([[1, 1, 0, 0, 0, 0, 0, 0], [1] * 8], [2.0, 3.0])
    a = np.array([edge(inst, 0), edge(inst, 0)])
    d = np.array([edge(inst, 1, True), edge(inst, 7, True)])
    res = run(inst, a, d, d.astype(float), np.array([2.0, 1.0]), np.array([2.0, 3.0]), k=1, planner=mpc_plan)
    assert res.unmet.sum() == pytest.approx(0.0, abs=1e-6)


def test_overestimated_energy_stops_when_full():
    inst = toy([[1] * 8], [1.0])                 # forecast 3 kWh, car is full after 1
    a, d = np.array([edge(inst, 0)]), np.array([edge(inst, 7, True)])
    res = run(inst, a, d, d.astype(float), np.array([3.0]), np.array([3.0]), k=1, planner=mpc_plan)
    assert res.R.sum() * 0.25 == pytest.approx(1.0, abs=1e-6)
    assert evaluate(inst, res.R)["over_rate_or_absent"] == 0


def test_adaptive_block_anticipates_wave_hourly():
    # Car 0 present all day; a wave of 3 cars arrives at slot 4 and must charge in slots 4-5.
    inst = toy([[1] * 8] + [[0] * 4 + [1, 1, 0, 0]] * 3, [4.0, 1.0, 1.0, 1.0])
    a = np.array([edge(inst, 0)] + [edge(inst, 4)] * 3)
    d = np.array([edge(inst, 7, True)] + [edge(inst, 5, True)] * 3)
    sc = Scenario(a[1:], d[1:], inst.energy[1:], inst.p_max[1:])
    ada = run(inst, a, d, d.astype(float), inst.energy, inst.energy, k=4, planner=adaptive_plan, scenarios=[sc])
    det = run(inst, a, d, d.astype(float), inst.energy, inst.energy, k=4, planner=mpc_plan)
    assert ada.unmet.sum() == pytest.approx(0.0, abs=1e-6)
    assert ada.R.sum(0).max() <= det.R.sum(0).max() + 1e-6


# ---------- forecasts ----------

def sessions():
    t0 = pd.Timestamp("2019-01-07 08:00", tz=TZ)
    rows = []
    for k in range(6):  # driver "a": 6 past sessions, always leaves 1 h after stated; 10 kWh of 20 requested
        day = t0 + pd.Timedelta(days=k)
        rows.append({"sessionID": f"a{k}", "userID": "a", "connectionTime": day,
                     "requestedDeparture_first": day + pd.Timedelta(hours=8),
                     "disconnectTime": day + pd.Timedelta(hours=9 + 0.1 * k),
                     "kWhDelivered": 10.0, "kWhRequested_first": 20.0,
                     "avg_kw_charging": 3.0 + 0.2 * k, "charging_h": 3.0})
    today = t0 + pd.Timedelta(days=30)
    rows.append({"sessionID": "new", "userID": "a", "connectionTime": today,
                 "requestedDeparture_first": today + pd.Timedelta(hours=8),
                 "disconnectTime": today + pd.Timedelta(hours=2),  # the future: must not be used
                 "kWhDelivered": 3.0, "kWhRequested_first": 20.0,
                 "avg_kw_charging": 6.5, "charging_h": 0.5})  # fast future session: must be ignored
    return pd.DataFrame(rows), today


def test_calibration_uses_only_the_past():
    df, today = sessions()
    cal = calibrate(df, today.normalize())
    assert cal.user_mu["a"] == pytest.approx(np.mean([1 + 0.1 * k for k in range(6)]))
    assert cal.ratio == pytest.approx(0.5)
    past_rates = pd.Series([3.0 + 0.2 * k for k in range(6)])
    assert cal.user_rate["a"] == pytest.approx(past_rates.quantile(0.9))  # the 6.5 kW future session is excluded


def test_plan_inputs_deterministic_and_robust():
    df, today = sessions()
    cal = calibrate(df, today.normalize())
    fc = car_forecasts(df, np.array(["new"]), cal)
    dep0, e0 = fc.plan_inputs(None)
    assert dep0.iloc[0] == today + pd.Timedelta(hours=8) and e0[0] == pytest.approx(10.0)
    dep1, e1 = fc.plan_inputs(1.0)
    shift_h = (dep1.iloc[0] - dep0.iloc[0]) / pd.Timedelta(hours=1)
    assert shift_h == pytest.approx(fc.mu_h[0] - fc.sigma_h[0])
    assert e1[0] == pytest.approx(20.0)  # gamma >= 1: plan for the full request


# ---------- day-ahead cap ----------

def test_day_ahead_caps():
    days = [(k, toy([[1] * 4], [e])) for k, e in enumerate([1.0, 2.0, 3.0])]  # peaks 1, 2, 3 kW
    caps = CapPlanner(c=0.01, lam=10.0).caps(days)
    assert caps["robust"] == pytest.approx(3.0)
    assert caps["two_stage"] == pytest.approx(3.0)  # shortfall very expensive -> cover the worst
    cheap = CapPlanner(c=10.0, lam=0.01).caps(days)
    assert cheap["two_stage"] == pytest.approx(0.0)  # capacity very expensive -> buy none


def test_minimum_rate_keeps_pace_from_plug_in():
    # One car, 8 slots, needs 2 kWh. Without a minimum the peak-minimizer spreads 1 kW flat;
    # with r_min = 2 kW it must charge >= 2 kW from plug-in until it has its energy.
    inst = toy([[1] * 8], [2.0])
    a, d = np.array([edge(inst, 0)]), np.array([edge(inst, 7, True)])
    for k in (1, 4):
        res = run(inst, a, d, d.astype(float), inst.energy, inst.energy, k=k, planner=mpc_plan, r_min_kw=2.0)
        cum = np.cumsum(res.R[0]) * 0.25
        need = np.minimum(2.0, 2.0 * 0.25 * np.arange(1, 9))
        assert (cum >= need - 1e-6).all() and res.unmet.sum() == pytest.approx(0.0, abs=1e-6)
    ada = run(inst, a, d, d.astype(float), inst.energy, inst.energy, k=4, planner=adaptive_plan,
              scenarios=[], r_min_kw=2.0)
    assert (np.cumsum(ada.R[0]) * 0.25 >= np.minimum(2.0, 0.5 * np.arange(1, 9)) - 1e-6).all()


def test_controller_plans_with_believed_rate_but_car_draws_true_rate():
    # Controller believes 4 kW, car can only take 2 kW: realized power never exceeds 2 kW.
    inst = toy([[1] * 4], [2.0], p_max=2.0)
    a, d = np.array([edge(inst, 0)]), np.array([edge(inst, 3, True)])
    res = run(inst, a, d, d.astype(float), inst.energy, inst.energy, k=1, planner=mpc_plan,
              p_plan=np.array([4.0]))
    assert res.R.max() <= 2.0 + 1e-9
    assert evaluate(inst, res.R)["over_rate_or_absent"] == 0
