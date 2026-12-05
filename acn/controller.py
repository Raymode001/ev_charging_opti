"""Unified online controller: deterministic / robust / adaptive MPC at any re-planning cadence,
with uncertain departures AND uncertain energy needs.

Re-planning cadence `k` (slots between re-plans): 1 = every 15 min (~ every event), 4 = hourly.
At a re-plan time t the controller knows only:
  * cars that have arrived by the end of slot t,
  * how much each has received, and whether it is already full (a charger can see this),
  * each car's planning inputs: an estimated departure and a planned energy need (forecast.py).
It solves a plan, applies its first k slots (the here-and-now block), then re-plans.
  * Cars arriving between re-plans wait (rate 0) until the next re-plan.
  * A car leaving earlier than believed stops charging; whatever it lacks is unmet energy.
  * A car still present after its estimate is assumed to leave at the end of the current block.
  * Energy learning: if a car has received its planned energy but is not full, the controller
    raises its target to the car's upper estimate (E_up) once.
Reality: each car absorbs at most its true need (inst.energy = kWhDelivered).

Minimum-progress guarantee (r_min_kw, e.g. 6 A x 208 V = 1.248 kW), a continuous stand-in for a
minimum charging rate: energy delivered by the end of each slot >= min(target_i, min(r_min, p_i) x
hours plugged in). A car ahead of this pace may briefly charge below r_min; the hardware rule "off or
>= r_min" would need binaries. At each re-plan this becomes lower bounds on the here-and-now block.

Planners (`plan_fn`):
  mpc_plan       min P + M*shortfall + eps*lateness over the rest of the day (online._solve_window);
                 deterministic or robust depending on the planning inputs passed in
  adaptive_plan  two-stage: here-and-now rates for the block (same in every scenario), wait-and-see
                 rates after the block per scenario; scenarios add the rest of the day's arrivals from
                 past same weekdays (adaptive.build_scenarios); minimizes the expected peak + penalty.
"""

from __future__ import annotations

from dataclasses import dataclass

import highspy
import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix

from acn.adaptive import Scenario
from acn.online import BIG_M, EPS, _solve_window
from acn.slots import Instance, availability, ns

INF = highspy.kHighsInf
TOL = 1e-6


@dataclass
class ControlResult:
    R: np.ndarray       # (n, T) realized average power
    unmet: np.ndarray   # (n,) kWh short of the TRUE need at departure
    n_solves: int


def _highs(cost, lo, hi, row_lo, row_hi, rows, cols, vals):
    A = coo_matrix((vals, (rows, cols)), shape=(len(row_lo), len(cost))).tocsc()
    lp = highspy.HighsLp()
    lp.num_col_, lp.num_row_ = A.shape[1], A.shape[0]
    lp.col_cost_, lp.col_lower_, lp.col_upper_ = np.asarray(cost), np.asarray(lo), np.asarray(hi)
    lp.row_lower_, lp.row_upper_ = np.asarray(row_lo), np.asarray(row_hi)
    lp.a_matrix_.format_ = highspy.MatrixFormat.kColwise
    lp.a_matrix_.start_, lp.a_matrix_.index_, lp.a_matrix_.value_ = A.indptr, A.indices, A.data
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.passModel(lp)
    h.run()
    if h.getModelStatus() != highspy.HighsModelStatus.kOptimal:
        raise RuntimeError(f"LP: {h.modelStatusToString(h.getModelStatus())}")
    return np.asarray(h.getSolution().col_value)


def mpc_plan(a: np.ndarray, rem: np.ndarray, p: np.ndarray, dt_h: float, peak: float,
             k: int, scen=None, lb: np.ndarray | None = None) -> np.ndarray:
    """Deterministic/robust MPC over the whole remaining window; returns the first k slots."""
    return _solve_window(a, rem, p, dt_h, peak, lb)[:, :k]


def adaptive_plan(a: np.ndarray, rem: np.ndarray, p: np.ndarray, dt_h: float, peak: float,
                  k: int, scen: list, lb: np.ndarray | None = None) -> np.ndarray:
    """Two-stage adaptive plan; returns the here-and-now rates (n, k).

    a: (n, W) believed availability of present cars from now on; scen: per scenario
    (availability (m, W) of that scenario's future cars, energy (m,), max rate (m,)[, probability]).
    Without the optional 4th element every scenario has probability 1/K.
    """
    n, W = a.shape
    k = min(k, W)
    K = max(len(scen), 1)
    prob = np.array([s[3] if len(s) > 3 else 1.0 for s in scen] or [1.0], float)
    prob = prob / prob.sum()
    ub = a * p[:, None]
    cost, lo, hi, row_lo, row_hi = [], [], [], [], []
    rows, cols, vals = [], [], []

    def add_cols(c, low, up):
        c = np.atleast_1d(np.asarray(c, float))
        start = len(cost)
        cost.extend(c)
        lo.extend(np.broadcast_to(np.asarray(low, float), c.shape))  # scalar bounds -> one per column
        hi.extend(np.broadcast_to(np.asarray(up, float), c.shape))
        return start

    def add_rows(lo_, hi_):
        start = len(row_lo)
        row_lo.extend(np.atleast_1d(lo_))
        row_hi.extend(np.atleast_1d(hi_))
        return start

    # Here-and-now block: x[i, j] for j < k (shared by all scenarios).
    xi, xj = np.nonzero(ub[:, :k] > 0)
    x_lo = np.zeros(len(xi)) if lb is None else np.minimum(lb[xi, xj], ub[xi, xj])
    x0 = add_cols(EPS * dt_h * (xj + 1), x_lo, ub[xi, xj])
    # Wait-and-see slots for present cars: y[i, j] for j >= k.
    yi, yj = np.nonzero(ub[:, k:] > 0)
    yj = yj + k
    for s_idx, (a_s, e_s, p_s, *_) in enumerate(scen or [(np.zeros((0, W)), np.zeros(0), np.zeros(0))]):
        w_s = prob[s_idx]
        P = add_cols(w_s, peak, INF)
        load = add_rows(np.full(W, -INF), np.zeros(W))
        rows.extend(load + np.arange(W))
        cols.extend(np.full(W, P))
        vals.extend(-np.ones(W))
        e_rows = add_rows(rem, rem)
        u = add_cols(np.full(n, BIG_M * w_s), 0.0, INF)
        rows.extend(e_rows + np.arange(n))
        cols.extend(u + np.arange(n))
        vals.extend(np.ones(n))
        # x appears in this scenario's energy and load rows
        xc = x0 + np.arange(len(xi))
        rows.extend(np.r_[e_rows + xi, load + xj])
        cols.extend(np.r_[xc, xc])
        vals.extend(np.r_[np.full(len(xi), dt_h), np.ones(len(xi))])
        y0 = add_cols(EPS * dt_h * (yj + 1) * w_s, 0.0, ub[yi, yj])
        yc = y0 + np.arange(len(yi))
        rows.extend(np.r_[e_rows + yi, load + yj])
        cols.extend(np.r_[yc, yc])
        vals.extend(np.r_[np.full(len(yi), dt_h), np.ones(len(yi))])
        # Scenario's future cars: they can charge only from the end of the block (they would
        # wait for the next re-plan in reality too).
        m = len(e_s)
        if m:
            zub = a_s * p_s[:, None]
            zub[:, :k] = 0.0
            zi, zj = np.nonzero(zub > 0)
            se = add_rows(e_s, e_s)
            v = add_cols(np.full(m, BIG_M * w_s), 0.0, INF)
            rows.extend(se + np.arange(m))
            cols.extend(v + np.arange(m))
            vals.extend(np.ones(m))
            z0 = add_cols(EPS * dt_h * (zj + 1) * w_s, 0.0, zub[zi, zj])
            zc = z0 + np.arange(len(zi))
            rows.extend(np.r_[se + zi, load + zj])
            cols.extend(np.r_[zc, zc])
            vals.extend(np.r_[np.full(len(zi), dt_h), np.ones(len(zi))])
    sol = _highs(cost, lo, hi, row_lo, row_hi, rows, cols, vals)
    X = np.zeros((n, k))
    X[xi, xj] = sol[x0:x0 + len(xi)]
    return np.clip(X, 0, ub[:, :k])


def run(inst: Instance, arrive: np.ndarray, depart: np.ndarray, dep_est: np.ndarray,
        E_plan: np.ndarray, E_up: np.ndarray, k: int = 1, planner=mpc_plan,
        scenarios: list[Scenario] | None = None, r_min_kw: float = 0.0,
        p_plan: np.ndarray | None = None, scenario_fn=None) -> ControlResult:
    """Simulate one day. Times are epoch ns; dep_est may contain NaN (= unknown: end of day).

    scenario_fn (optional, adaptive only): called at each re-plan with the current slot's end
    (epoch ns); returns [(Scenario, probability), ...] chosen from what is known by then
    (acn/knn_scenarios.py). Without it, `scenarios` are used with equal probabilities.
    """
    T, dt = inst.T, pd.Timedelta(hours=inst.dt_h)
    step = int(dt / pd.Timedelta(nanoseconds=1))
    s0 = ns(inst.slot_starts)
    end = s0[-1] + step
    est = np.where(np.isnan(dep_est), end, dep_est).astype(np.int64)
    E_true = inst.energy
    # Rates the controller *believes* (causal estimate); the car's true rate is inst.p_max.
    p_bel = inst.p_max if p_plan is None else np.asarray(p_plan, float)
    target = np.asarray(E_plan, float).copy()  # controller's current belief of each car's need
    raised = np.zeros(inst.n, bool)
    got = np.zeros(inst.n)
    # Hours each car has been plugged in before each slot (observed as the day unfolds).
    plugged_before = np.cumsum(np.c_[np.zeros(inst.n), availability(arrive, depart, inst.slot_starts, dt)],
                               axis=1)[:, :T] * inst.dt_h
    R = np.zeros((inst.n, T))
    peak, solves = 0.0, 0
    plan, plan_idx, plan_t0, plan_a0 = None, None, 0, None
    for t in range(T):
        slot_end = s0[t] + step
        if t % k == 0:
            full = got >= E_true - TOL
            # Energy learning: planned amount delivered but the car still draws power.
            learn = ~full & ~raised & (got >= target - TOL)
            target[learn] = np.maximum(target[learn], E_up[learn])
            raised |= learn
            known = (arrive < slot_end) & (depart > s0[t]) & ~full & (target - got > TOL)
            plan = None
            if known.any():
                idx = np.nonzero(known)[0]
                block_end = s0[t] + k * step
                believed = np.where(est[idx] > s0[t], est[idx], block_end)
                a = availability(arrive[idx], np.minimum(believed, end), inst.slot_starts[t:], dt)
                scen = None
                if planner is adaptive_plan:
                    scen = []
                    chosen = scenario_fn(slot_end) if scenario_fn is not None else \
                        [(sc, 1.0) for sc in scenarios or []]
                    for sc, w_sc in chosen:
                        fut = sc.arrive >= slot_end
                        a_s = availability(sc.arrive[fut], np.minimum(sc.depart[fut], end),
                                           inst.slot_starts[t:], dt) if fut.any() else np.zeros((0, T - t))
                        scen.append((a_s, sc.energy[fut], sc.p_max[fut], w_sc))
                rem = np.maximum(target[idx] - got[idx], 0)
                lb = None
                if r_min_kw > 0:
                    kk = min(k, a.shape[1])
                    rate = np.minimum(r_min_kw, p_bel[idx])
                    hours = plugged_before[idx, t][:, None] + np.cumsum(a[:, :kk], axis=1) * inst.dt_h
                    need = np.minimum(target[idx][:, None], rate[:, None] * hours) - got[idx][:, None]
                    lb = np.zeros((len(idx), kk))
                    done = np.zeros(len(idx))
                    for j in range(kk):  # slot by slot: just enough to stay on the minimum pace
                        lb[:, j] = np.clip((need[:, j] - done) / inst.dt_h, 0, a[:, j] * p_bel[idx])
                        done += lb[:, j] * inst.dt_h
                plan = planner(a, rem, p_bel[idx], inst.dt_h, peak, k, scen, lb)
                plan_idx, plan_t0, plan_a0 = idx, t, a
                solves += 1
        if plan is None or t - plan_t0 >= plan.shape[1]:
            continue
        j = t - plan_t0
        idx = plan_idx
        a_act = availability(arrive[idx], depart[idx], inst.slot_starts[t:t + 1], dt)[:, 0]
        a_bel = plan_a0[:, j]
        frac = np.divide(a_act, a_bel, out=np.zeros_like(a_act), where=a_bel > 0)
        r = plan[:, j] * np.minimum(frac, 1.0)
        r = np.minimum(r, a_act * inst.p_max[idx])  # a car cannot draw more than it truly can
        r = np.minimum(r, np.maximum(E_true[idx] - got[idx], 0) / inst.dt_h)  # a full car stops
        R[idx, t] = r
        got[idx] += r * inst.dt_h
        peak = max(peak, R[:, t].sum())
    return ControlResult(R, np.maximum(E_true - got, 0.0), solves)
