"""Final experiment: one storyline, uncertain departures AND energy needs, three re-planning cadences.

Per JPL weekday (2019-01 -> 2020-02). Physics and the oracle use each car's true rate (acn/rates.py,
all data); every online controller only knows forecasts calibrated on sessions that ended before
that day (acn/forecast.py): departures, energy needs AND charging rates.

    oracle            offline LP, knows every arrival, departure and true energy (lower bound)
  All optimization policies (oracle, MPC, adaptive) guarantee minimum progress at 6 A (1.25 kW): by
  any moment a car has at least what 6 A since plug-in would give (or its need). Not a per-slot
  hardware minimum: a car ahead of pace may briefly charge below 6 A.
    uncontrolled      full power from plug-in until the car is full
    det_<cad>         deterministic MPC: trusts stated departure and forecast energy
    robust_g<G>_<cad> robust MPC: departure - G*sigma_i, energy raised toward the request
    adaptive_<cad>    adaptive MPC: + scenarios of the rest of the day (4 past same weekdays)
    adaptive_robust_g0.5_<cad>
    dayahead_twostage / dayahead_robust   cap chosen at 03:00 from 4 past same weekdays, then equal sharing
    equal_share_x<m>  equal sharing with cap = m x oracle peak (reference curve; cap uses hindsight)
  <cad> = 15min (re-plan every slot, ~every event) or hourly.

    adaptive_knn[_robust_g0.5]_<cad>   (--set knn) adaptive MPC with the same 4 past same weekdays, but
                      each weighted by how much it resembles today so far (acn/knn_scenarios.py)

Usage:  python -m acn.run_final [--start 2019-01-01 --end 2020-02-29] [--set main|knn]
Writes results/final/final_<start>_<end>.csv (one row per day x policy), or final_knn_... for --set knn.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import pandas as pd

from acn.adaptive import build_scenarios
from acn.baselines import equal_share, uncontrolled
from acn.clean import load_clean
from acn.controller import adaptive_plan, mpc_plan, run
from acn.day_ahead import CapPlanner, past_same_weekdays
from acn.forecast import calibrate, car_forecasts
from acn.knn_scenarios import KnnScenarios
from acn.metrics import evaluate
from acn.models import min_peak
from acn.rates import RATE_COL, estimate_car_rates
from acn.slots import Instance, daily_instances, ns, usable_sessions

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "final"
SITE = "jpl"
CADENCES = {"15min": 1, "hourly": 4}
GAMMAS = (0.5, 1.0, 1.5)
K_SCEN = 4
# Only used to weigh peak against shortfall when choosing the day-ahead cap (results are in kW and %).
# SCE TOU-8 Option E monthly demand charge, $8.83/kW-month (OpenEI URDB 5c802c755457a3773e4b0dbc,
# effective 2015-03 -> 2019-02), spread over 21 weekdays; LAM = $1 per kWh not delivered.
C_PER_KW_DAY = 8.83 / 21
LAM = 1.0
R_MIN_KW = 6 * 208 / 1000  # 6 A at 208 V: lowest pilot signal of the AeroVironment EVSEs (acnportal)
EQ_MULT = (1.0, 1.2, 1.4, 1.6, 1.8, 2.0)


def _ns(s: pd.Series) -> np.ndarray:
    out = np.full(len(s), np.nan)
    ok = s.notna().to_numpy()
    out[ok] = ns(s[ok]).astype(float)
    return out


_RATE_CACHE: dict = {}


def _causal_rates(df: pd.DataFrame):
    """rate_fn for past days: rates estimated from sessions that ended before that day (cached)."""
    def fn(day_start):
        if day_start not in _RATE_CACHE:
            _RATE_CACHE[day_start] = calibrate(df, day_start).rate(df["userID"])
        return _RATE_CACHE[day_start]
    return fn


def day_rows(inst: Instance, df: pd.DataFrame, caps: CapPlanner) -> list[dict]:
    day_start = inst.slot_starts[0]
    s = df.set_index("sessionID").loc[inst.session_ids]
    arrive, depart = ns(s["connectionTime"]), ns(s["disconnectTime"])
    cal = calibrate(df, day_start)
    fc = car_forecasts(df, inst.session_ids, cal)
    base = {"date": day_start.date(), "weekday": day_start.day_name(), "n_sessions": inst.n,
            "energy_kwh": float(inst.energy.sum()),
            "energy_forecast_kwh": float(fc.E_f.sum())}

    def row(policy, R, unmet=None, **extra):
        ev = evaluate(inst, R)
        u = ev["unmet_kwh"] if unmet is None else float(unmet.sum())
        n_u = ev["n_sessions_unmet"] if unmet is None else int((unmet > 0.01).sum())
        # Share of cars that ever fall behind the 6 A minimum pace while plugged in and not yet full.
        cum = np.cumsum(R, axis=1) * inst.dt_h
        pace = np.minimum(inst.energy[:, None],
                          np.minimum(R_MIN_KW, inst.p_max)[:, None] * np.cumsum(inst.avail, axis=1) * inst.dt_h)
        behind = ((pace - cum) > 0.01).any(axis=1).mean()
        return {**base, "policy": policy, "peak_kw": ev["peak_kw"], "unmet_kwh": u,
                "share_cars_below_min_rate": float(behind),
                "unmet_frac": u / inst.energy.sum(), "n_sessions_unmet": n_u,
                "violations": ev["over_rate_or_absent"] + ev["neg_rate"], **extra}

    oracle = min_peak(inst, r_min_kw=R_MIN_KW).R
    rows = [row("oracle", oracle), row("uncontrolled", uncontrolled(inst))]
    # Scenario cars get the same causal rate estimate the controller would use.
    scen = build_scenarios(df.assign(p_hat=cal.rate(df["userID"])), day_start, K_SCEN, "p_hat")
    variants = [("det", None, mpc_plan)] + [(f"robust_g{g:g}", g, mpc_plan) for g in GAMMAS] + \
               [("adaptive", None, adaptive_plan), ("adaptive_robust_g0.5", 0.5, adaptive_plan)]
    for cad, k in CADENCES.items():
        for name, gamma, planner in variants:
            dep, E_plan = fc.plan_inputs(gamma)
            res = run(inst, arrive, depart, _ns(dep), E_plan, fc.E_max, k=k, planner=planner,
                      scenarios=scen, r_min_kw=R_MIN_KW, p_plan=fc.p_hat)
            rows.append(row(f"{name}_{cad}", res.R, res.unmet, n_solves=res.n_solves))
    past = past_same_weekdays(df, SITE, day_start, K_SCEN, RATE_COL, rate_fn=_causal_rates(df))
    for name, C in caps.caps(past).items():
        if np.isfinite(C):
            rows.append(row(f"dayahead_{name}", equal_share(inst, C), cap_kw=C))
    lp_peak = rows[0]["peak_kw"]
    for m in EQ_MULT:
        rows.append(row(f"equal_share_x{m:.1f}", equal_share(inst, m * lp_peak)))
    return rows


def knn_day_rows(inst: Instance, df: pd.DataFrame) -> list[dict]:
    """Adaptive MPC with similarity-weighted scenarios (acn/knn_scenarios.py), alone and + robust.

    Same simulator, forecasts, planning inputs and scenario days as `day_rows`; only the scenario
    probabilities differ (recomputed at each re-plan). Policy names: adaptive_knn[_robust_g0.5]_<cadence>.
    """
    day_start = inst.slot_starts[0]
    s = df.set_index("sessionID").loc[inst.session_ids]
    arrive, depart = ns(s["connectionTime"]), ns(s["disconnectTime"])
    cal = calibrate(df, day_start)
    fc = car_forecasts(df, inst.session_ids, cal)
    base = {"date": day_start.date(), "weekday": day_start.day_name(), "n_sessions": inst.n,
            "energy_kwh": float(inst.energy.sum()), "energy_forecast_kwh": float(fc.E_f.sum())}
    past = df.assign(p_hat=cal.rate(df["userID"]))  # scenario cars: causal rate estimates
    today = s.reset_index()
    rows = []
    selector = KnnScenarios(past, today, day_start, cal, "p_hat")
    for cad, k in CADENCES.items():
        for suffix, gamma in (("", None), ("_robust_g0.5", 0.5)):
            dep, E_plan = fc.plan_inputs(gamma)
            res = run(inst, arrive, depart, _ns(dep), E_plan, fc.E_max, k=k, planner=adaptive_plan,
                      r_min_kw=R_MIN_KW, p_plan=fc.p_hat, scenario_fn=selector)
            ev = evaluate(inst, res.R)
            u = float(res.unmet.sum())
            cum = np.cumsum(res.R, axis=1) * inst.dt_h
            pace = np.minimum(inst.energy[:, None], np.minimum(R_MIN_KW, inst.p_max)[:, None]
                              * np.cumsum(inst.avail, axis=1) * inst.dt_h)
            rows.append({**base, "policy": f"adaptive_knn{suffix}_{cad}",
                         "peak_kw": ev["peak_kw"], "unmet_kwh": u,
                         "share_cars_below_min_rate": float(((pace - cum) > 0.01).any(axis=1).mean()),
                         "unmet_frac": u / inst.energy.sum(),
                         "n_sessions_unmet": int((res.unmet > 0.01).sum()),
                         "violations": ev["over_rate_or_absent"] + ev["neg_rate"],
                         "n_solves": res.n_solves})
    return rows


def run_window(start: str, end: str, policy_set: str = "main") -> pd.DataFrame:
    df = estimate_car_rates(usable_sessions(load_clean(SITE)))
    caps = CapPlanner(C_PER_KW_DAY, LAM)
    rows = []
    for inst in daily_instances(df, SITE, start, end, rate_col=RATE_COL):
        if inst.n < 5 or inst.slot_starts[0].dayofweek >= 5:
            continue
        rows += knn_day_rows(inst, df) if policy_set == "knn" else day_rows(inst, df, caps)
    return pd.DataFrame(rows)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", default="2019-01-01")
    p.add_argument("--end", default="2020-02-29")
    p.add_argument("--set", choices=("main", "knn"), default="main",
                   help="main: all policies above; knn: adaptive MPC with similarity-weighted scenarios only")
    a = p.parse_args()
    t = time.perf_counter()
    out = run_window(a.start, a.end, a.set)
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / (f"final_{a.start}_{a.end}.csv" if a.set == "main" else f"final_knn_{a.start}_{a.end}.csv")
    out.to_csv(f, index=False)
    print(f"{out['date'].nunique()} weekdays in {time.perf_counter() - t:.0f}s -> {f.relative_to(ROOT)}")
    print(out.groupby("policy")[["peak_kw", "unmet_frac", "violations"]].median().round(3).to_string())


if __name__ == "__main__":
    main()
