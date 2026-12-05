"""Departure-uncertainty experiment: offline LP vs online MPC with different departure estimates.

For every operational day, with per-car observed rates (rates.py):
    offline_lp        perfect information (knows all arrivals and departures): lower bound on peak
    mpc_<estimator>   rolling horizon, sees cars only once they arrive; departures from the estimator
    mpc_*_rmin<A>     same, plus an online minimum-progress guarantee (8 A = 1.66 kW, 16 A = 3.33 kW)
    uncontrolled      full speed from plug-in
    equal_share       site cap = the mpc_driver peak of that day (same peak, compare unmet energy)

Writes results/online/online_<site>_<start>_<end>.csv, one row per (day, policy).

Usage:
    python -m acn.run_online --site jpl --start 2019-01-01 --end 2020-02-29
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import pandas as pd

from acn.adaptive import build_scenarios, simulate_adaptive
from acn.baselines import equal_share, uncontrolled
from acn.clean import load_clean
from acn.metrics import evaluate
from acn.models import min_peak
from acn.online import departure_estimates, simulate
from acn.rates import RATE_COL, estimate_car_rates
from acn.slots import Instance, daily_instances, ns, usable_sessions

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "online"
ESTIMATORS = ("true", "driver", "conservative", "none")
AMPS_TO_KW = 208 / 1000
# (policy name, estimator, minimum-progress rate in kW)
POLICIES = [(f"mpc_{e}", e, 0.0) for e in ESTIMATORS] + [
    (f"mpc_{e}_rmin{a}A", e, a * AMPS_TO_KW) for e in ("driver", "none") for a in (8, 12, 16)
]
# Equal sharing is causal and needs no departure info; trace it at caps = m x offline LP peak.
EQ_MULTIPLIERS = (1.0, 1.2, 1.4, 1.6, 1.8, 2.0)
# Robust MPC: per-driver uncertainty set, protection level Gamma (L13 "price of robustness").
GAMMAS = (0.0, 0.25, 0.5, 0.75, 1.0, 1.5)
ROBUST_POLICIES = [(f"mpc_robust_g{g:g}", f"robust_g{g:g}", 0.0) for g in GAMMAS]
# Policy sets: each writes its own CSV so families can be run separately and combined later.
POLICY_SETS = {"core": POLICIES, "robust": ROBUST_POLICIES, "adaptive": []}
# Adaptive MPC (plan.md / L15): (policy name, scenarios K, departure estimator for present cars)
ADAPTIVE_POLICIES = [("mpc_adaptive_k4", 4, "robust_g0"),
                     ("mpc_adaptive_k4_robust_g0.5", 4, "robust_g0.5")]


def _ns_or_nan(s: pd.Series) -> np.ndarray:
    out = np.full(len(s), np.nan)
    ok = s.notna().to_numpy()
    if ok.any():
        out[ok] = ns(s[ok]).astype(float)
    return out


def day_rows(inst: Instance, sess: pd.DataFrame, estimates: dict, policies: list,
             baselines: bool = True) -> list[dict]:
    s = sess.set_index("sessionID").loc[inst.session_ids]
    arrive, depart = ns(s["connectionTime"]), ns(s["disconnectTime"])
    base = {"date": inst.slot_starts[0].date(), "weekday": inst.slot_starts[0].day_name(),
            "n_sessions": inst.n, "energy_kwh": float(inst.energy.sum())}

    def row(policy: str, R: np.ndarray, unmet: np.ndarray | None = None) -> dict:
        ev = evaluate(inst, R)
        u = ev["unmet_kwh"] if unmet is None else float(unmet.sum())
        n_u = ev["n_sessions_unmet"] if unmet is None else int((unmet > 0.01).sum())
        return {**base, "policy": policy, "peak_kw": ev["peak_kw"], "unmet_kwh": u,
                "unmet_frac": u / inst.energy.sum(), "n_sessions_unmet": n_u,
                "violations": ev["over_rate_or_absent"] + ev["neg_rate"]}

    est_ns = {e: _ns_or_nan(est.loc[inst.session_ids]) for e, est in estimates.items()}
    rows = []
    for name, e, r_min in policies:
        res = simulate(inst, arrive, depart, est_ns[e], r_min_kw=r_min)
        rows.append(row(name, res.R, res.unmet))
    if not baselines:
        return rows
    rows = [row("offline_lp", min_peak(inst).R), row("uncontrolled", uncontrolled(inst))] + rows
    cap = next(r["peak_kw"] for r in rows if r["policy"] == "mpc_driver")
    rows.append(row("equal_share_at_mpc_driver_peak", equal_share(inst, cap)))
    lp_peak = rows[0]["peak_kw"]
    for m in EQ_MULTIPLIERS:
        rows.append(row(f"equal_share_x{m:.1f}", equal_share(inst, m * lp_peak)))
    return rows


def adaptive_rows(inst: Instance, sess: pd.DataFrame, estimates: dict) -> list[dict]:
    s = sess.set_index("sessionID").loc[inst.session_ids]
    arrive, depart = ns(s["connectionTime"]), ns(s["disconnectTime"])
    rows = []
    for name, k, e in ADAPTIVE_POLICIES:
        scen = build_scenarios(sess, inst.slot_starts[0], k, RATE_COL)
        res = simulate_adaptive(inst, arrive, depart, _ns_or_nan(estimates[e].loc[inst.session_ids]), scen)
        ev = evaluate(inst, res.R)
        u = float(res.unmet.sum())
        rows.append({"date": inst.slot_starts[0].date(), "weekday": inst.slot_starts[0].day_name(),
                     "n_sessions": inst.n, "energy_kwh": float(inst.energy.sum()), "policy": name,
                     "peak_kw": ev["peak_kw"], "unmet_kwh": u, "unmet_frac": u / inst.energy.sum(),
                     "n_sessions_unmet": int((res.unmet > 0.01).sum()), "n_scenarios": len(scen),
                     "violations": ev["over_rate_or_absent"] + ev["neg_rate"]})
    return rows


def run(site: str, start: str, end: str, policy_set: str = "core",
        weekdays_only: bool = True) -> pd.DataFrame:
    df = estimate_car_rates(usable_sessions(load_clean(site)))
    policies = POLICY_SETS[policy_set]
    needed = {e for _, e, _ in policies} | ({e for *_, e in ADAPTIVE_POLICIES} if policy_set == "adaptive" else set())
    estimates = {e: departure_estimates(df, e) for e in needed}
    rows = []
    for inst in daily_instances(df, site, start, end, rate_col=RATE_COL):
        if inst.n == 0 or (weekdays_only and inst.slot_starts[0].dayofweek >= 5):
            continue
        if policy_set == "adaptive":
            rows += adaptive_rows(inst, df, estimates)
        else:
            rows += day_rows(inst, df, estimates, policies, baselines=policy_set == "core")
    return pd.DataFrame(rows)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--site", default="jpl")
    p.add_argument("--start", default="2019-01-01")
    p.add_argument("--end", default="2020-02-29")
    p.add_argument("--set", choices=list(POLICY_SETS), default="core",
                   help="core: baselines + MPC variants; robust: robust MPC Gamma sweep; "
                        "adaptive: scenario-based adaptive MPC")
    a = p.parse_args()
    t = time.perf_counter()
    out = run(a.site, a.start, a.end, a.set)
    OUT.mkdir(parents=True, exist_ok=True)
    prefix = "online" if a.set == "core" else f"online_{a.set}"
    f = OUT / f"{prefix}_{a.site}_{a.start}_{a.end}.csv"
    out.to_csv(f, index=False)
    wk = out[out["n_sessions"] >= 5]
    print(f"{out['date'].nunique()} weekdays in {time.perf_counter() - t:.0f}s -> {f.relative_to(ROOT)}")
    print(wk.groupby("policy")[["peak_kw", "unmet_frac", "n_sessions_unmet", "violations"]]
          .median().round(3).to_string())


if __name__ == "__main__":
    main()
