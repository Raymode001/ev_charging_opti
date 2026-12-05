"""Adaptive (scenario-based) MPC: two-stage stochastic re-planning every 15 minutes.

Follows plan.md ("MPC with adaptive optimization basis") and the L15 framework:

    here-and-now  x_i       charging rate of each car already plugged in, for the current slot t
                            (non-anticipative: the same in every scenario)
    scenarios     s = 1..K  the rest of the day as it unfolded on the K most recent same weekdays
                            (strictly past data: no lookahead), with equal probability 1/K
    wait-and-see  y^s, z^s  future rates (slots > t) of present cars (y) and of the scenario's
                            future arrivals (z), chosen per scenario

    min  (1/K) sum_s [ P^s + M (sum_i u^s_i + sum_j v^s_j) ] + eps * (early-charging tie-break)
    s.t. present car i, every s:   x_i dt + sum_{tau>t} y^s_{i,tau} dt + u^s_i = E^rem_i
         scenario car j in s:      sum_{tau>t} z^s_{j,tau} dt + v^s_j = E_j
         slot t, every s:          sum_i x_i <= P^s
         slot tau > t, every s:    sum_i y^s_{i,tau} + sum_j z^s_{j,tau} <= P^s
         P^s >= peak so far;  bounds 0 <= rate <= availability x car max rate

Only x is applied; the controller then re-plans at the next slot with what it has learned.
Present cars' departures are point estimates from `online.departure_estimates` (default: the
bias-corrected driver estimate, "robust_g0"); passing "robust_g<G>" combines adaptive (arrival
scenarios) with robust (departure uncertainty sets) protection.

Compared with `online.simulate` (deterministic MPC), the difference is that the controller
*anticipates* cars that will probably arrive later today, so it does not spend the peak budget
early on present cars only to be surprised by the morning wave.
"""

from __future__ import annotations

from dataclasses import dataclass

import highspy
import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix

from acn.online import BIG_M, EPS, OnlineResult
from acn.slots import Instance, availability, ns

INF = highspy.kHighsInf


@dataclass
class Scenario:
    """Future cars of one historical day, re-dated onto today's slot grid (epoch ns)."""
    arrive: np.ndarray
    depart: np.ndarray
    energy: np.ndarray
    p_max: np.ndarray


def build_scenarios(sessions: pd.DataFrame, today_start: pd.Timestamp, k: int, rate_col: str,
                    boundary_hour: int = 3, max_weeks_back: int = 8) -> list[Scenario]:
    """The k most recent same-weekday operational days before today that had any sessions."""
    out = []
    for w in range(1, max_weeks_back + 1):
        if len(out) == k:
            break
        start = today_start - pd.DateOffset(weeks=w)  # wall-clock shift: DST-safe
        end = start + pd.DateOffset(days=1)
        d = sessions[(sessions["connectionTime"] >= start) & (sessions["disconnectTime"] <= end)]
        if d.empty:
            continue
        shift = pd.DateOffset(weeks=w)
        out.append(Scenario(ns(d["connectionTime"] + shift), ns(d["disconnectTime"] + shift),
                            d["kWhDelivered"].to_numpy(float), d[rate_col].to_numpy(float)))
    return out


def _solve_adaptive(a_now: np.ndarray, a_fut: np.ndarray, rem: np.ndarray, p: np.ndarray,
                    scen: list[tuple[np.ndarray, np.ndarray, np.ndarray]], dt_h: float,
                    peak_floor: float, lb0: np.ndarray | None) -> np.ndarray:
    """One adaptive MPC step. Returns the here-and-now rates x (n,).

    a_now: (n,) present cars' availability in slot t; a_fut: (n, W) in slots t+1..t+W.
    scen: per scenario (availability (m_s, W) of future cars, energy (m_s,), p_max (m_s,)).
    """
    n, W = a_fut.shape
    K = len(scen)
    rows, cols, vals = [], [], []
    cost, lo, hi = [], [], []
    row_lo, row_hi = [], []

    def add_col(c, low, up):
        cost.append(c)
        lo.append(low)
        hi.append(up)
        return len(cost) - 1

    def add_row(low, up):
        row_lo.append(low)
        row_hi.append(up)
        return len(row_lo) - 1

    # Here-and-now: x_i (shared by all scenarios).
    x_ub = a_now * p
    x_lb = np.zeros(n) if lb0 is None else np.minimum(lb0, x_ub)
    x = [add_col(EPS * dt_h, float(x_lb[i]), float(x_ub[i])) for i in range(n)]

    fut_ub = a_fut * p[:, None]
    pi, pt = np.nonzero(fut_ub > 0)
    for a_s, e_s, p_s in scen:
        P = add_col(1.0 / K, peak_floor, INF)
        load_now = add_row(-INF, 0.0)
        load_fut = [add_row(-INF, 0.0) for _ in range(W)]
        for r in [load_now, *load_fut]:
            rows.append(r)
            cols.append(P)
            vals.append(-1.0)
        # Present cars: energy row couples here-and-now x_i with this scenario's future y.
        e_rows = [add_row(float(rem[i]), float(rem[i])) for i in range(n)]
        for i in range(n):
            rows += [e_rows[i], load_now]
            cols += [x[i], x[i]]
            vals += [dt_h, 1.0]
            u = add_col(BIG_M / K, 0.0, INF)
            rows.append(e_rows[i])
            cols.append(u)
            vals.append(1.0)
        for i, t in zip(pi, pt, strict=True):
            y = add_col(EPS * dt_h * (t + 2) / K, 0.0, float(fut_ub[i, t]))
            rows += [e_rows[i], load_fut[t]]
            cols += [y, y]
            vals += [dt_h, 1.0]
        # Scenario's future arrivals.
        z_ub = a_s * p_s[:, None]
        for j in range(len(e_s)):
            er = add_row(float(e_s[j]), float(e_s[j]))
            v = add_col(BIG_M / K, 0.0, INF)
            rows.append(er)
            cols.append(v)
            vals.append(1.0)
            for t in np.nonzero(z_ub[j] > 0)[0]:
                z = add_col(EPS * dt_h * (t + 2) / K, 0.0, float(z_ub[j, t]))
                rows += [er, load_fut[t]]
                cols += [z, z]
                vals += [dt_h, 1.0]

    A = coo_matrix((vals, (rows, cols)), shape=(len(row_lo), len(cost))).tocsc()
    lp = highspy.HighsLp()
    lp.num_col_, lp.num_row_ = A.shape[1], A.shape[0]
    lp.col_cost_ = np.asarray(cost)
    lp.col_lower_ = np.asarray(lo)
    lp.col_upper_ = np.asarray(hi)
    lp.row_lower_ = np.asarray(row_lo)
    lp.row_upper_ = np.asarray(row_hi)
    lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    lp.a_matrix_.start_ = A.indptr
    lp.a_matrix_.index_ = A.indices
    lp.a_matrix_.value_ = A.data
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.passModel(lp)
    h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal:
        raise RuntimeError(f"adaptive MPC LP: {h.modelStatusToString(h.getModelStatus())}")
    sol = np.asarray(h.getSolution().col_value)
    return np.clip(sol[:n], 0, x_ub)


def simulate_adaptive(inst: Instance, arrive: np.ndarray, depart: np.ndarray, est_depart: np.ndarray,
                      scenarios: list[Scenario], r_min_kw: float = 0.0) -> OnlineResult:
    """Rolling-horizon adaptive control of one day; same information and reality model as
    online.simulate, plus scenarios of the rest of the day."""
    T, dt = inst.T, pd.Timedelta(hours=inst.dt_h)
    step = int(dt / pd.Timedelta(nanoseconds=1))
    s0 = ns(inst.slot_starts)
    horizon_end = s0[-1] + step
    est = np.where(np.isnan(est_depart), horizon_end, est_depart).astype(np.int64)

    R = np.zeros((inst.n, T))
    rem = inst.energy.copy()
    gone = np.zeros(inst.n, bool)
    unmet = np.zeros(inst.n)
    present_h = np.zeros(inst.n)
    peak, solves = 0.0, 0
    for t in range(T):
        slot_end = s0[t] + step
        leaving = ~gone & (depart <= s0[t])
        unmet[leaving] = rem[leaving]
        rem[leaving] = 0.0
        gone |= leaving
        known = ~gone & (arrive < slot_end) & (rem > 1e-9)
        if not known.any():
            continue
        idx = np.nonzero(known)[0]
        believed = np.where(est[idx] > s0[t], est[idx], slot_end)
        a_all = availability(arrive[idx], np.minimum(believed, horizon_end), inst.slot_starts[t:], dt)
        lb0 = None
        if r_min_kw > 0:
            hours = present_h[idx] + a_all[:, 0] * inst.dt_h
            target = np.minimum(inst.energy[idx], np.minimum(r_min_kw, inst.p_max[idx]) * hours)
            lb0 = np.clip((target - (inst.energy[idx] - rem[idx])) / inst.dt_h, 0, None)
        scen = []
        fut_slots = inst.slot_starts[t + 1:]
        for sc in scenarios:
            future = sc.arrive >= slot_end  # scenario cars that have not "arrived" yet
            if len(fut_slots) and future.any():
                a_s = availability(sc.arrive[future], np.minimum(sc.depart[future], horizon_end), fut_slots, dt)
                scen.append((a_s, sc.energy[future], sc.p_max[future]))
            else:
                scen.append((np.zeros((0, len(fut_slots))), np.zeros(0), np.zeros(0)))
        x = _solve_adaptive(a_all[:, 0], a_all[:, 1:], rem[idx], inst.p_max[idx], scen,
                            inst.dt_h, peak, lb0)
        solves += 1
        a_act = availability(arrive[idx], depart[idx], inst.slot_starts[t:t + 1], dt)[:, 0]
        frac = np.divide(a_act, a_all[:, 0], out=np.zeros_like(a_act), where=a_all[:, 0] > 0)
        r = np.minimum(x * np.minimum(frac, 1.0), rem[idx] / inst.dt_h)
        R[idx, t] = r
        rem[idx] -= r * inst.dt_h
        present_h[idx] += a_act * inst.dt_h
        peak = max(peak, R[:, t].sum())
    unmet[~gone] = rem[~gone]
    return OnlineResult(R, unmet, solves)
