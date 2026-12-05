# Project Guide: Workplace EV Charging Scheduling

The **reference** for the project: how the code works, what the data looks like, how each model is formulated, which decisions we made and why, and every result with its source file.

Last updated 2026-12-05. Every number below was produced by the code in this repo; the files listed next to each result reproduce it.

> **Final storyline (report, slides, video):** section 10.5 and `notebooks/main_results.ipynb`. That run combines our pipeline with Janhavi's energy-need uncertainty, a 6 A minimum charging rate, causal (past-only) forecasts, and three re-planning cadences. Sections 10.0–10.4 are the earlier analyses that led there.

**Companion documents:**
- [`docs/PROCESS_NOTES.md`](docs/PROCESS_NOTES.md): the *story* — order of analyses, dead ends, TA meeting (who said what), and how `plan.md` maps to what we built.
- [`LITERATURE.md`](LITERATURE.md): related work with verified citations.
- [`report/`](report/): drafts of the technical report, slides (both built to PDF) and video script.

---

## 1. The problem in one paragraph

A workplace charging site pays a monthly demand charge on its peak power and must be wired for that peak. If every car charges at full speed when it plugs in ("uncontrolled"), the morning arrival wave creates a sharp spike, although most cars stay parked 7–9 hours. We split each day into 15-minute slots and choose how fast each car charges in each slot, to **minimize the site's peak power while every car still gets its energy before it leaves**.

We then ask how much of that gain survives **real-world uncertainty**: cars arrive unannounced and drivers leave earlier or later than they said. We answer this with a causal online simulation and three course methods:
- **robust optimization** (uncertainty sets on departures; L13–L14);
- **adaptive optimization** (scenario-based two-stage re-planning; L15);
- a **two-stage stochastic** model for the monthly power cap.

Benchmarks are uncontrolled charging and equal sharing of a site cap. Data: real sessions from ACN-Data (JPL garage).

---

## 2. Quick start

```bash
pip install -r requirements.txt                    # or: uv pip install -r requirements.txt

python -m acn.fetch --site all --from-raw          # rebuild session CSVs from committed data/raw (offline, no token)
python -m acn.clean --site all                     # clean, flag, print validation report
python -m pytest -q                                # 94 tests (66 unit + 28 data-integrity)

# Experiments (each writes CSVs under results/)
python -m acn.run_core --site jpl --start 2019-01-01 --end 2020-02-29     # offline LP vs baselines
python -m acn.sensitivity                          # 9 sensitivity scenarios (~2 min)
python -m acn.stochastic --rates observed          # two-stage cap value curves; also --rates uniform
python -m acn.run_online                           # online policies under departure uncertainty (~5 min)
python -m acn.run_online --set robust              # robust MPC, Gamma sweep (~2 min)
python -m acn.run_online --set adaptive            # adaptive MPC, past-weekday scenarios (~20 min)
python -m acn.run_final                            # FINAL experiment (~12 min; split with --start/--end to parallelize)

# Results and deliverables
jupyter lab notebooks/                             # 4 executed notebooks with figures
cd report && pandoc report.md -o report.pdf --pdf-engine=xelatex \
          && pandoc slides.md -t beamer -o slides.pdf --pdf-engine=xelatex
```

To download fresh data instead of using the committed copy, put `API_TOKEN=<token>` (free from ev.caltech.edu/dataset) in `.env` and run `python -m acn.fetch --site all`. `.env` is gitignored.

---

## 3. Repository layout

```
ev_charging_opti/
├── acn/                         # all project code (Python package; run modules with python -m)
│   ├── fetch.py                 # ACN-Data API download; --from-raw rebuilds offline from data/raw
│   ├── clean.py                 # timezone conversion, derived columns, data-quality flags, report
│   ├── slots.py                 # sessions -> 15-min scheduling instances (Instance)
│   ├── rates.py                 # per-car max charging rate estimated from observed charging
│   ├── baselines.py             # uncontrolled + equal sharing
│   ├── models.py                # offline peak-minimizing LP (PuLP + HiGHS), optional smoothing
│   ├── metrics.py               # peaks, unmet energy, feasibility checks
│   ├── run_core.py              # offline LP vs baselines -> results/core_*.csv
│   ├── sensitivity.py           # sensitivity scenarios -> results/sensitivity/*.csv
│   ├── stochastic.py            # two-stage stochastic site cap -> results/two_stage/*.csv
│   ├── online.py                # online controller (deterministic + robust MPC), departure estimators
│   ├── adaptive.py              # adaptive (scenario) MPC
│   ├── run_online.py            # online experiment, --set core|robust|adaptive -> results/online/*.csv
│   ├── forecast.py              # causal (past-only) departure + energy forecasts, robust planning inputs
│   ├── controller.py            # unified controller: deterministic/robust/adaptive, any cadence, energy uncertainty, min rate
│   ├── day_ahead.py             # day-ahead cap (two-stage or robust over past same weekdays) + equal sharing
│   ├── run_final.py             # FINAL experiment -> results/final/*.csv
│   ├── analysis.py              # notebook helpers: schedules, equal-sharing min cap, cap sweep
│   └── plots.py                 # every figure, one consistent style
├── notebooks/                   # executed; figures saved to results/figures/
│   ├── main_results.ipynb       # FINAL storyline: data → oracle → deterministic/robust/adaptive → cadence → cap
│   ├── core_results.ipynb       # offline LP vs baselines (uniform 6.656 kW rates)
│   ├── sensitivity.ipynb        # car rates, charger max, minimum rate, Caltech, day types
│   ├── two_stage.ipynb          # two-stage cap: SAA, EVPI, VSS, out-of-sample
│   └── online_uncertainty.ipynb # online policies: deterministic, robust, adaptive, frontier
├── tests/                       # 84 tests (counts per file in section 9)
├── data/
│   ├── raw/<site>/YYYY-MM.json  # raw API pages, exactly as returned (committed)
│   ├── <site>_sessions.csv      # flattened sessions, UTC
│   └── <site>_clean.csv         # + local times, derived columns, flag_* columns
├── results/
│   ├── core_<site>_<mode>_*.csv # offline LP vs baselines, one row per day
│   ├── sensitivity/             # one CSV per scenario
│   ├── two_stage/               # unmet-vs-cap curves and daily optimal peaks, train/test
│   ├── online/                  # online_*.csv (core), online_robust_*.csv, online_adaptive_*.csv
│   └── figures/                 # all PNGs
├── report/                      # report.md/.pdf, slides.md/.pdf, video_script.md
├── docs/PROCESS_NOTES.md        # internal narrative
├── PROJECT_GUIDE.md             # this file
├── LITERATURE.md                # related work
├── dataset_EDA.ipynb            # original team notebook (sort bug, section 4.4); superseded by acn/fetch.py
└── requirements.txt
```

`plan.md` (Raymond's robust/adaptive plan) lives on `main` on GitHub, not on this branch; it joins when the branch is merged.

---

## 4. Data

### 4.1 Source
- **ACN-Data**, Caltech's Adaptive Charging Network: <https://ev.caltech.edu/dataset> [Lit. 1].
- Session metadata through the REST API, `https://ev.caltech.edu/api/v1/sessions/<site>`, with the token as the HTTP username.
- Not used: the per-session time-series endpoint (`/ts`, slow), and `tongxin-li/ACN-Data-Static` (time series only; its session file is empty).

### 4.2 Coverage (matches the API's own totals; checked by tests)

| Site | Sessions | Local dates | Unique stationIDs | Notes |
|---|---|---|---|---|
| caltech | 31,424 | 2018-04-25 → 2021-09-13 | 55 | 54 Level-2 chargers + 1 DC fast charger (`2-39-81-4550`, from 2020-11-18) |
| jpl | 33,638 | 2018-09-05 → 2021-09-13 | 52 | Employees only; regular weekdays |
| office001 | 1,683 | 2019-03-25 → 2021-09-13 | 8 | ~2.6 sessions/weekday; too small to be interesting |

### 4.3 Fields we use

| Field | Meaning |
|---|---|
| `connectionTime`, `disconnectTime` | Plug-in and unplug (UTC in the API) |
| `doneChargingTime` | When energy stopped flowing (missing for ~6%) |
| `kWhDelivered` | Energy actually delivered |
| `stationID`, `spaceID`, `siteID`, `clusterID` | Hardware and location identifiers |
| `userID` | Present for app users (~97% at JPL); enables per-driver history |
| `userInputs` (app users only) | `kWhRequested`, `requestedDeparture`, `minutesAvailable`, `milesRequested`, `WhPerMile`, `modifiedAt` |

Drivers sometimes edit their request mid-session (one session has 7 edits; 90% never edit). We keep both:
- `kWhRequested`, `requestedDeparture`, … = the **last** edit;
- `*_first` = the **first** input, i.e. what a scheduler knows at plug-in. **All online models use the first input.**

### 4.4 Data quirks and how we handle them

| Issue | Evidence | Handling |
|---|---|---|
| `sort=-connectionTime` is **descending** | Returns 2021-09 first | `fetch.py` sorts ascending. The original notebook assumed the opposite and downloaded one day (51 sessions) plus 11 empty months |
| API page size capped at 100 | `max_results=1000` returns 100 | `fetch.py` pages at 100 |
| Times are UTC | Plug-ins cluster 13:00–16:00 UTC = 6–9 am Pacific | Parse as UTC, convert to `America/Los_Angeles` (DST never ambiguous) |
| **Data outage** (Caltech, JPL) | No sessions 2020-08-04 → 2020-11-17 (106 days) | Avoid this window |
| COVID collapse | Volume drops from 2020-03 | Use the pre-COVID window (D2) |
| Caltech regime change, Nov 2018 | ~2,400 → ~900 sessions/month; app usage 6% → 85% | Don't mix 2018 with 2019. Likely paid charging starting; not verified |
| DC fast charger (Caltech) | Station `2-39-81-4550`: median 30.5 kW, 44 min dwell | Excluded (`slots.DCFC_STATIONS`); irrelevant pre-COVID |
| Unpadded IDs | 2,081 Caltech rows (Oct 2018) have `siteID` `'2'`, `clusterID` `'39'` | Raw and sessions layers keep API values; `clean.py` zero-pads both (found by the integrity tests) |
| `doneChargingTime` before plug-in (27) or after unplug (2) | Logging noise | Soft flags |
| Sessions over 24 h | 0.8% at Caltech | Soft flag |
| Duplicate station + time (JPL: 2) | | Hard flag, excluded |
| Requested energy ≫ delivered | Median delivered/requested: 0.60 JPL, 0.53 Caltech, 0.29 office001; first request ≈ 1.6× delivered | Schedule on delivered energy (D3) |
| **Stated departures are noisy** | JPL pre-COVID, first stated: actual − stated median +0.5 h, IQR [−0.5, +2.1] h; **39% off by > 2 h; 35% leave earlier** (sessions with a stated departure) | The uncertainty studied in the online models |
| **Quiet alternate Fridays** | About every other Friday has 25–45 sessions instead of ~70 (fits a 9/80 schedule; not verified) | Day-type analysis; reason for K = 4 adaptive scenarios (D23) |
| **Arrivals are not Poisson** | Variance/mean of arrivals: 5.7 per day over all weekdays, 0.34 on busy days; 3.1 in the 06:00 hour, ≈ 1 at midday | Historical-day scenarios instead of a Poisson model (D23) |

### 4.5 Data-quality flags (`clean.py`)
Nothing is deleted at cleaning time; each row gets `flag_*` columns and `ok` ("no hard flag").
- **Hard** (excluded from scheduling): `flag_dup_session_id`, `flag_dup_station_time`, `flag_nonpositive_dwell`, `flag_nonpositive_energy`, `flag_infeasible_at_max_kw` (energy > dwell × max rate).
- **Soft** (informational): `flag_station_overlap`, `flag_tiny_energy`, `flag_missing_done`, `flag_done_before_connect`, `flag_done_after_disconnect`, `flag_overnight`, `flag_long_dwell_24h`, `flag_dst_day`, `flag_request_before_connect`, `flag_request_nonpositive`.

> **Gotcha:** read cleaned data with `acn.clean.load_clean(site)`, not `pd.read_csv`. A plain `read_csv` returns times and dates as strings, which silently breaks date matching.

---

## 5. Pipeline

```
ACN API ─fetch.py─▶ data/raw/*.json ─▶ <site>_sessions.csv (UTC) ─clean.py─▶ <site>_clean.csv
                                                                                 │
                                       slots.usable_sessions (ok, not DCFC, energy > 0)
                                       [+ rates.estimate_car_rates → per-car p_i]
                                                                                 │
                                slots.daily_instances / weekly_instances (Instance)
                                                                                 │
        ┌──────────────────────────────┬───────────────────────────┬────────────┴───────────────┐
  OFFLINE (perfect info)          PLANNING                     ONLINE (causal simulation)
  models.min_peak (LP)            stochastic.py                online.simulate        (deterministic / robust MPC)
  baselines.uncontrolled          (two-stage cap,              adaptive.simulate_adaptive (adaptive MPC)
  baselines.equal_share           SAA over days)               baselines (uncontrolled, equal sharing)
        │                              │                            │
  run_core.py, sensitivity.py     results/two_stage/          run_online.py --set core|robust|adaptive
        └──────────────────────── metrics.evaluate ─────────────────┘
                                         ▼
                              results/*.csv  →  notebooks  →  results/figures, report/
```

### 5.1 `fetch.py`
- Finds each site's first and last session; downloads month by month (`where` filter on `connectionTime`); caches each month's raw JSON atomically (resumable); fails loudly if the count differs from the server's `_meta.total`.
- `--from-raw` rebuilds the sessions CSVs from `data/raw` with no network or token (byte-identical; tested).

### 5.2 `clean.py`
Parses times to Pacific; adds `dwell_h`, `charging_h`, `idle_h`, `avg_kw_dwell`, `avg_kw_charging`, `local_date`, `weekday`, `is_weekend`, `arrival_hour`, `app_user`, `departure_error_h` (and `_first_h`); adds the flags of 4.5; zero-pads `siteID`/`clusterID`; prints the validation report.

### 5.3 `slots.py`: the `Instance` object

| Attribute | Shape | Meaning |
|---|---|---|
| `slot_starts` | (T,) | Local start time of each slot (T = 96, or 92/100 on DST days) |
| `dt_h` | scalar | Slot length in hours (0.25) |
| `session_ids` | (n,) | Sessions in this horizon |
| `energy` | (n,) | Energy target $E_i$ (kWh), clipped to what is physically deliverable |
| `avail` | (n, T) | Fraction of slot $t$ that car $i$ is plugged in, $a_{it}\in[0,1]$ |
| `p_max` | (n,) | Each car's max power $p_i$: 6.656 kW for all, or per-car from `rates.py` (`rate_col="p_obs_kw"`) |
| `day_index` | (T,) | Operational day of each slot |
| `info` | dict | Sessions dropped at the boundary; energy clipped |

### 5.4 Runners
- **`run_core.py`**: per day, solves the LP, runs uncontrolled, runs equal sharing with that day's cap = the LP's optimal peak; one row per day (`peak_*_kw`, `peak_reduction`, `unmet_equal_share_*`, `lp_violations`, `n_dropped_boundary`, `n_clipped`, `solve_s`).
- **`sensitivity.py`**: the scenarios in `SCENARIOS`, one CSV each in `results/sensitivity/`; also computes equal sharing's minimum cap that delivers all energy (bisection). Finished scenarios are skipped unless `--force`.
- **`stochastic.py`**: `StageTwo` (one day's stage-2 LP in HiGHS, re-solved warm for any cap), `unmet_curves`, `solve_saa`, `wait_and_see`, `evpi_vss`, `policy_table`, `extensive_form` (validation).
- **`run_online.py`**: `--set core` (offline LP, uncontrolled, deterministic MPC variants, minimum-progress variants, equal sharing at caps 1.0–2.0× the offline peak), `--set robust` (Γ sweep), `--set adaptive` (adaptive MPC, adaptive + robust). One row per (day, policy).

---

## 6. Decisions made

| # | Decision | Choice | Why | Alternatives considered |
|---|---|---|---|---|
| D1 | Data source | ACN API, all three sites, full history | Static repo has no sessions; team CSVs were broken | Website download (pre-Oct-2019 timestamp bug) |
| D2 | Main site and window | **JPL, 2019-01-01 → 2020-02-29** (pre-COVID) | Largest, most stable: ~65 sessions/weekday, 97% app users | Caltech (site comparison); JPL 2020-11 → 2021-09 |
| D3 | Energy target $E_i$ | **`kWhDelivered`**, hard constraint | Defined for every session; feasible by construction; no penalty weight to tune | `kWhRequested`: ~23% exceed $p_i$ × dwell; inflated ~1.6× |
| D4 | Slot length | 15 min | Project spec; 15-min demand interval used for billing | |
| D5 | Partial slots | **Fractional availability** $a_{it}$ | Exact; rounding can't make a session infeasible | Inner rounding: 879 JPL sessions infeasible; outer: charges absent cars |
| D6 | Day boundary | **03:00 local** | Fewest crossing sessions at JPL (0.22% vs 1.37% at midnight) | Midnight |
| D7 | Horizon | **Daily** model (drops 44 crossing sessions at JPL) **and weekly** (drops 3) | Weekly keeps overnight sessions; same peaks at JPL and Caltech | Rolling windows |
| D8 | Objective | **Daily peak** (and, weekly, sum of daily peaks or max over horizon) | The project goal; the max matches billing-period demand charges | Peak + energy (team moved to a single objective) |
| D9 | Charger max rate | **32 A × 208 V = 6.656 kW** | acnportal's EVSE model; JPL: 3 of 20,291 sessions exceed it, by ~0.05 kWh | 7 kW (old assumption) |
| D10 | Minimum rate | Optional **minimum-progress** constraint (LP) | Protects early leavers and stays linear | Semi-continuous "rate ≥ r_min while charging" (MIP) |
| D11 | DC fast charger | Excluded | ~50 kW, no flexibility, not in acnportal's Caltech network | Treat as fixed load |
| D12 | Equal-sharing cap | (a) the LP's optimal peak (same peak, compare unmet); (b) the **smallest cap that delivers all energy** (compare peaks); (c) a sweep 1.0–2.0× the LP peak | Each answers a different question; (b) and (c) used in the headline and the online frontier | A fixed site cap (transformer) |
| D13 | Solver | PuLP 2.x + **HiGHS**; highspy directly for the stage-2 and online LPs | PuLP 4.x broke the classic API; bundled CBC is x86-only on Apple Silicon; highspy allows warm re-solves | Gurobi (installed, not needed) |
| D14 | Infeasible energy | Clip $E_i$ to $p_i\sum_t a_{it}\Delta t$; count it | 3 sessions at JPL (metering noise) with uniform rates | Drop them |
| D15 | **Per-car max rate** | User's **90th-percentile** observed rate (kWh / charging hours); else the session's own rate; else the median. Clamped to [kWh/dwell, 6.656] | Rates are bimodal (~3.3 / ~6 kW, on-board chargers) and stable per user (CV 0.24); high quantile because ACN throttled some sessions. **Used for the headline and all online results.** Looks ahead in time (fine offline) | Uniform 6.656 kW (overstates savings by ~9 points) |
| D16 | Two-stage scenarios | Historical **weekdays**: train 2019 (260), test Jan–Feb 2020 (43) | Real days; train/test checks out-of-sample cost | Synthetic days |
| D17 | Prices | Demand charge **$20/kW-month** ÷ 21 weekdays = $0.952/kW per weekday; unmet penalty λ swept $0.1–100/kWh (base $1) | ≈ SCE TOU-8 facilities-related demand charge ($19.31–23.71/kW; year unverified). λ has no market price | |
| D18 | Two-stage solution | Tabulate each day's unmet-vs-cap curve (1 kW grid), 1-D minimize; validated against the extensive form | One first-stage variable + convex recourse ⇒ exact up to grid; price sweeps are free | Extensive form for 260 days |
| D19 | **Online information model** | Re-plan every 15 min; a car is visible from the slot it arrives in; energy need known at plug-in; departure = driver's **first** stated time (median dwell by arrival hour if missing) | Realistic and causal; isolates *departure* uncertainty; first input is what is known at plug-in | Re-plan only on arrival (weaker); use last edit (look-ahead) |
| D20 | **Online objective** | Min peak + $M$·(expected shortfall) + ε·(lateness); $P \ge$ peak so far; $M = 1000$, ε = $10^{-4}$ | Delivering energy dominates; ties broken toward charging early (ACN's quick-charge idea) | Pure peak (defers everything) |
| D21 | **Names** | **Deterministic MPC** = re-optimize assuming no further arrivals, trusting stated departures; **robust MPC** = uncertainty sets on departures | The TA meeting used "robust" for the first; we reserve it for the course meaning (L13) | |
| D22 | **Robust uncertainty set** | Per car: $d_i \ge \hat d_i - \Gamma\sigma_i$, $\hat d_i$ = stated + $\mu_i$; $\mu_i, \sigma_i$ = mean/std of that driver's errors (≥ 5 stated sessions, else site-level); Γ ∈ {0, 0.25, 0.5, 0.75, 1, 1.5} | Data-driven, per driver; constraint-wise robustness (L14): each energy constraint involves one car, so a budget across cars collapses to this | Budget across cars (equivalent here); one shift for everyone ("cautious") |
| D23 | **Adaptive scenarios** | The rest of today as it happened on the **K = 4** most recent same weekdays (past data only), equal probability | Plan + TA; arrivals aren't Poisson (4.4); last week alone is uncorrelated with today (−0.08, alternate Fridays), 4 weeks mix day types | K = 8 (not tested); fitted Poisson (rejected by the data); weighted scenarios |
| D24 | **Comparing online policies** | Medians over 297 weekdays of peak and unmet %, plus one cost per day = $0.952 × peak + λ × unmet kWh | Peak and unmet trade off; the cost uses the same prices as D17 | |
| D25 | LP tie-break | Optional `smooth=True`: second LP keeps each day's peak and minimizes each car's highest instantaneous power | The LP optimum isn't unique; the plain solution looks erratic per car | |

| D26 | **Final storyline** | One story: data → oracle → deterministic → robust → adaptive → cadence → monthly cap; earlier analyses kept as supporting | Team decision (Dec 5): one flow, not complementary analyses; fewer analyses | Presenting our work and Janhavi's notebook side by side |
| D27 | **Energy uncertainty** (from Janhavi) | Controller plans with forecast E_f = 0.62 × first request (no-app: past mean); true need = `kWhDelivered`; upper estimate = request (no-app: past 95th pct) | Real-data uncertainty; ratio stable (0.615 train vs 0.618 test) | Her price, derating and supply uncertainty (synthetic) → future work |
| D28 | **Causal calibration** | All forecast statistics from sessions that ended before the day (expanding window) | No look-ahead; 92% of sessions have ≥ 5 prior stated sessions for their driver (61% with a fixed 2018 split) | Janhavi's fixed 2018 → 2019 split |
| D29 | **Cadences** | Every 15 min (≈ every event), hourly (here-and-now block = the hour; late arrivals wait), day-ahead (cap at 03:00 + equal sharing) | Team: "adaptive over a day vs over an hour" | Event-triggered only |
| D30 | **Minimum charging rate in all optimization policies** | 6 A (1.248 kW) as minimum progress, i.e. ≥ 6 A from plug-in until full | Without it 36% of cars have a slot below 6 A in the optimal schedule; it is the proposal's protection for early leavers | Semi-continuous MIP |
| D31 | **Tariff (weight only)** | SCE TOU-8 Option E, $8.83/kW-month (OpenEI URDB 5c802c755457a3773e4b0dbc) vs $1/kWh unmet; results reported in kW and % only | Team: focus on peak, not money; online-sourced rate | $20/kW-month (unverified), GS-2 $7.98 (Janhavi) |
| D32 | **Energy learning** | If a car has received its forecast but is not full, raise its target to the upper estimate (once) | Observable by a charger; helps only when there is slack (a peak-minimizer spreads charging thin) | None |
---

## 7. How we modelled it

### 7.1 Notation

| Symbol | Meaning | Code |
|---|---|---|
| $i = 1..n$ | Charging sessions (cars) | `session_ids` |
| $t = 1..T$ | 15-min slots | `slot_starts` |
| $\Delta t$ | Slot length, 0.25 h | `dt_h` |
| $a_{it}\in[0,1]$ | Fraction of slot $t$ car $i$ is plugged in | `avail` |
| $E_i$ | Energy target (kWh) = `kWhDelivered`, clipped | `energy` |
| $p_i$ | Car $i$'s max power (6.656 kW, or per-car estimate) | `p_max` |
| $d(t)$ | Operational day of slot $t$ | `day_index` |
| $r_{it}\ge 0$ | **Decision:** average power to car $i$ in slot $t$ (kW) | `R[i, t]` |
| $P_d$ | Peak site power on day $d$ | `peaks` |

Because $r_{it}$ is an average over the slot, $\sum_i r_{it}$ is the 15-minute average demand, which is what utilities bill on.

### 7.2 Offline LP (`models.min_peak`) — the oracle

$$
\min_{r,P}\ \sum_d P_d \quad\text{s.t.}\quad 0 \le r_{it} \le a_{it}p_i,\qquad \sum_t r_{it}\Delta t = E_i,\qquad \sum_i r_{it} \le P_{d(t)}
$$

- `objective="max"`: minimize $z + \varepsilon\sum_d P_d$ with $P_d \le z$ (one peak per horizon; ε stops non-peak days from being arbitrary).
- Variables only where $a_{it}>0$; a JPL day (~70 cars × 96 slots) solves in ~0.01 s.
- Without boundary-crossing sessions, the weekly sum-of-daily-peaks model splits into 7 daily LPs.
- `smooth=True` (D25): fix each $P_d$ at its optimum, then minimize $\sum_i m_i$ with $r_{it} \le a_{it} m_i$.

### 7.3 Minimum progress (optional)

$$
\sum_{s\le t} r_{is}\Delta t \;\ge\; \min\Big(E_i,\ \min(r_{\min},p_i)\sum_{s\le t} a_{is}\Delta t\Big)\qquad \forall i,t
$$

A car leaving at any moment has at least what charging at $r_{\min}$ would have given it. The right-hand side is data, so this is linear. It is a **robust constraint over the widest uncertainty set**: it must hold for every possible departure time. Hardware (acnportal): AeroVironment EVSEs accept 6–32 A (min 6 A ≈ 1.25 kW); ClipperCreek only {0, 8, 16, 24, 32} A (the MIP extension).

### 7.4 Baselines (`baselines.py`) — causal, need no departure information
- **Uncontrolled:** $r_{it} = \min(a_{it}p_i,\ \text{remaining}_i/\Delta t)$ from plug-in.
- **Equal sharing with cap $C$:** each slot, $C$ is split equally among cars present and still needing energy, each capped at $\min(a_{it}p_i,\ \text{remaining}_i/\Delta t)$; unusable shares go to the others (water-filling).

### 7.5 Metrics (`metrics.py`)
Peak (max over horizon, and per day); unmet energy $\sum_i \max(0, E_i - \sum_t r_{it}\Delta t)$ in kWh, % and number of sessions; feasibility (negative rates, rate above limit or while absent) — 0 in every run.

### 7.6 Per-car rates (`rates.py`, D15)
$p_i$ = the user's 90th-percentile observed rate, clamped to $[E_i/\text{dwell}_i,\ 6.656]$. Everything above holds with per-car $p_i$.

### 7.7 Two-stage stochastic cap (`stochastic.py`)

$$
\min_{C\ge 0}\ c\,C + \frac1S\sum_{s=1}^S \lambda\,U_s(C),\qquad
U_s(C)=\min_{r,u\ge0}\Big\{\textstyle\sum_i u_i:\ r_{it}\le a_{it}p_i,\ \sum_t r_{it}\Delta t+u_i=E_i,\ \sum_i r_{it}\le C\ \forall t\Big\}
$$

- Stage 1: cap $C$ (demand charge $c$ per kW per weekday). Stage 2: each historical weekday under $C$, shortfall $u$ penalized at λ.
- $U_s$ is convex, piecewise linear, non-increasing ⇒ tabulate on a 1 kW grid, minimize in 1-D; checked against the extensive form.
- Policies: two-stage (SAA); mean-day plan (EEV: $C$ = mean daily optimal peak); median-day; worst-case (max); wait-and-see (each day its own cap). EVPI = RP − WS, VSS = EEV − RP.
- The recourse is **offline within the day** (day-to-day uncertainty only).

### 7.8 Online control (`online.py`): deterministic and robust MPC
Every 15 min, with the cars present, their remaining energy $E_i^{\text{rem}}$ and believed availability $\hat a_{is}$ (from the departure estimate):

$$
\min\ P + M\sum_i u_i + \varepsilon\sum_{i,s} s\,r_{is}\Delta t\quad\text{s.t.}\quad \sum_{s\ge t} r_{is}\Delta t + u_i = E_i^{\text{rem}},\quad 0\le r_{is}\le \hat a_{is}p_i,\quad \sum_i r_{is}\le P,\quad P\ge\text{peak so far}
$$

- Only slot $t$'s rates are applied. Cars leave at their **actual** time; their remaining energy is unmet. A car still present after its estimate is assumed to leave at the end of the current slot.
- **Departure estimators** (`departure_estimates`):
  - `true` (actual departure; isolates unknown arrivals);
  - `driver` (first stated; fallback: median dwell by arrival hour) — the **deterministic MPC**;
  - `conservative` (stated + 25th-percentile site error);
  - `none` (everyone leaves at 03:00);
  - `robust_g<Γ>` — the **robust MPC**: $\hat d_i - \Gamma\sigma_i$ with $\hat d_i$ = stated + $\mu_i$ (D22). Leaving later only helps, so planning to finish by the earliest departure in the set is the robust counterpart. `robust_g0` is the bias-corrected deterministic plan.
- **Online minimum progress** (`r_min_kw`): a lower bound on each car's current-slot rate so delivered ≥ min(E, min(r_min, p_i) × hours plugged in); re-planning every slot enforces it throughout.

### 7.9 Adaptive MPC (`adaptive.py`)
Every 15 min, a two-stage stochastic program (L15):
- **Here-and-now** $x_i$: each present car's rate in slot $t$, the same in all scenarios (non-anticipativity).
- **Scenarios** $s=1..K$: cars that arrived *after the current time of day* on the K = 4 most recent same weekdays (past data only), re-dated to today; equal probability.
- **Wait-and-see**: future rates $y^s$ for present cars and $z^s$ for each scenario's future arrivals.

$$
\min\ \frac1K\sum_s\Big(P^s + M\big(\textstyle\sum_i u^s_i + \sum_j v^s_j\big)\Big) + \varepsilon\cdot\text{lateness}
$$
$$
\text{s.t.}\ x_i\Delta t + \textstyle\sum_{\tau>t} y^s_{i\tau}\Delta t + u^s_i = E^{\text{rem}}_i,\quad \sum_{\tau>t} z^s_{j\tau}\Delta t + v^s_j = E^s_j,\quad \sum_i x_i \le P^s,\quad \sum_i y^s_{i\tau} + \sum_j z^s_{j\tau} \le P^s,\quad P^s \ge \text{peak so far}
$$

Present cars' departures come from `robust_g0` (bias-corrected) or `robust_g0.5` (adaptive + robust). Same information and reality model as 7.8.

---

## 8. Assumptions and parameters (with sources)

| Parameter | Value | Source / status |
|---|---|---|
| Charger max power | 6.656 kW (32 A × 208 V) | acnportal `acnsim/models/evse.py` (simulator default, not a spec sheet) |
| Per-car max power | User's 90th-pct observed rate, ≤ 6.656 kW | `rates.py`, from data; looks ahead in time |
| EVSE minimum | 6 A ≈ 1.25 kW (AV); discrete 8/16/24/32 A (CC) | acnportal `evse.py` |
| Caltech transformer | **150 kW**; two 80 A pods | acnportal `caltech_acn.py`; a 2019 Caltech page says 300 "kWh" for 80+ ports — **these disagree**. Not used in any result |
| JPL transformers | 45 kW + 150 kW | acnportal `jpl_acn.py`. The uniform-rate uncontrolled peak (254 kW) exceeds them; the observed-rate one (210 kW) still does |
| Demand charge | $20/kW-month (÷ 21 weekdays) | ≈ SCE TOU-8 facilities-related demand ($19.31–23.71/kW in the RTP schedule; year unverified) |
| Unmet penalty λ | $1/kWh base; swept $0.1–100 | Modelling choice |
| Online penalty / tie-break | $M = 1000$, ε = $10^{-4}$ | `online.py` (D20) |
| Robust set | ≥ 5 stated sessions for a per-driver μ, σ; Γ ∈ [0, 1.5] | `online.py` (D22); per-driver σ median 2.3 h |
| Adaptive scenarios | K = 4, up to 8 weeks back, equal weights | `adaptive.py` (D23) |
| Timezone | America/Los_Angeles | API `timezone` field |
| Literature | 7 papers in `LITERATURE.md`; citations verified except [4] (Guo et al. 2017: venue/authors unconfirmed) | |

---

## 9. Validation

**94 tests** (`python -m pytest -q`): 66 unit tests + 28 data-integrity checks.

| File | Tests | Covers |
|---|---|---|
| `test_clean.py` | 19 | UTC→local (summer/winter), late-UTC → previous local day, DST dwell and dates, zero/negative dwell and energy, infeasible energy, duplicates, station overlap, done-after-disconnect tolerance, zero-session days, first/last driver input, `siteID`/`clusterID` padding, `load_clean` round trip |
| `test_scheduling.py` | 15 | Fractional slots, DST day lengths (92/96/100), boundary drops, weekly instances, energy clipping, water-filling, uncontrolled, equal sharing, **hand-solved LP**, random LP vs uncontrolled, daily vs max objective, minimum progress, smoothing keeps the peak |
| `test_extensions.py` | 9 | Per-car rates in baselines and LP, r_min above a slow car's rate, rate-estimation sources and bounds, stage-2 unmet by hand, **grid SAA = extensive form**, WS ≤ RP, cap rises with λ |
| `test_analysis_online.py` | 8 | Equal-sharing min cap by hand, cap sweep monotone, occupancy, every plot renders, online MPC with true departures delivers all and never beats the offline peak, optimistic estimate → unmet removed by min progress, estimators |
| `test_robust_adaptive.py` | 5 | Per-driver μ/σ (own vs site), robust estimate = stated + μ − Γσ, **adaptive anticipates a wave and reaches the exact optimal peak**, adaptive with no future cars = deterministic, physical limits |
| `test_final.py` | 10 | Causal calibration (past only), deterministic/robust planning inputs, controller = old simulator when all is known, hourly cadence makes late arrivals wait, energy under-forecast (learned too late vs robust fix; learning with slack), over-forecast stops when full, adaptive anticipates a wave at hourly cadence, minimum rate at 15-min/hourly/adaptive, day-ahead caps |
| `test_data_integrity.py` | 28 | Per site: counts = server totals across raw/sessions/clean, same IDs in order, identical energy and times, `--from-raw` byte-identical, re-clean reproduces flags, no missing months, valid raw files, one siteID; across sites: unique IDs, 3 siteIDs, totals add up |

**Checks on real data:**
- Downloaded counts equal the API totals; rebuild from raw is byte-identical.
- Dropped-session counts match independent estimates (44 daily, 3 weekly at JPL).
- Zero rate/presence violations in every run: offline LP (420 days), all online policies (297 days × 27 policies).
- Equal sharing's unmet energy never increases with its cap (bisection valid); all 303 two-stage curves are non-increasing and convex.
- Offline ranking optimized < equal sharing < uncontrolled holds on 296 of 297 weekdays (observed rates).
- Every figure was inspected after rendering; report and slides were rendered and checked page by page.

---

## 10. Results

**Headlines:**
1. With perfect information and each car's observed rate, the LP cuts JPL's median weekday peak **from 210 to 84 kW (−58.5%, 95% CI 58.1–59.2%)**.
2. Online, a deterministic optimizer that trusts stated departures leaves **10.2%** of energy undelivered — three times equal sharing at the same peak (3.5%).
3. **Adaptive MPC** brings the peak to **86 kW** (oracle: 84) with 7.2% unmet, worth $41/day over the deterministic MPC with the same estimate. **Adaptive + robust** reaches 104 kW / 3.6%.
4. Equal sharing still has the lowest combined cost online. **Departures, not arrivals, are the binding uncertainty.**
5. Planning the monthly cap with a two-stage model saves $55/weekday (VSS) over planning for an average day.

### 10.0 Offline, uniform 6.656 kW rates (`core_results.ipynb`, `results/core_jpl_*.csv`)

JPL 2019-01 → 2020-02, 297 weekdays with ≥ 5 sessions; daily mode.

| Metric | Median | 10th–90th pct |
|---|---|---|
| Sessions per day | 72 | 34–78 |
| Uncontrolled peak | 254 kW | 77–281 kW |
| LP peak | 81 kW | 36–94 kW |
| Peak reduction | 67% | 54–72% |
| Equal-sharing unmet at the LP's peak | 8.6% | 6.6–11.7% |
| Equal sharing's minimum full-delivery cap | 144 kW (−40%) | |

- Weekly mode (both objectives) gives the same peaks. Equal sharing needs ~1.8× the LP peak to deliver everything on the median day.
- **Caltech daily vs weekly:** daily drops 487 overnight sessions; weekly keeps 434. Median reduction 66.8% in both (LP peak 23.6 vs 23.7 kW).
- **LP schedules are not unique**; with `smooth=True` the 2019-09-23 peak is unchanged (80.05 kW) and the median per-car maximum power drops from 6.66 to 4.43 kW.
- These uniform-rate numbers overstate savings; use 10.1's observed-rate row for headlines.

### 10.1 Sensitivity (`sensitivity.ipynb`, `results/sensitivity/`)

Peak each method needs to deliver 100% of energy (equal sharing: smallest full-delivery cap). Medians over 297 JPL weekdays; bootstrap 95% CI on the median.

| Scenario | Uncontrolled | Equal sharing | LP | LP reduction (95% CI) | Equal-sharing reduction |
|---|---|---|---|---|---|
| All cars 6.656 kW | 254 | 144 | 81 | 67.1% [66.6, 67.6] | 40.0% |
| **Observed per-car rates** | **210** | **166** | **84** | **58.5% [58.1, 59.2]** | **14.8%** |
| All cars 5.0 kW | 213 | 210 | 82 | 60.1% | 0.4% |
| All cars 3.3 kW (13.6% of energy clipped) | 152 | 152 | 75 | 48.6% | 0.1% |
| Observed + min 6 A (1.25 kW) | 210 | 166 | 86 | 57.6% | 14.8% |
| Observed + min 8 A (1.66 kW) | 210 | 166 | 87 | 57.0% | 14.8% |
| Observed + min 16 A (3.33 kW) | 210 | 166 | 128 | 38.6% | 14.8% |
| Caltech, all cars 6.656 kW | 73 | 50 | 24 | 66.8% | 26.1% |
| Caltech, observed rates | 66 | 51 | 24 | 62.9% | 18.6% |

- Realistic rates lower the reduction from 67% to 58.5%, mostly by lowering the inflated uncontrolled peak.
- Equal sharing degrades as cars get slower (less slack: any cap leaves someone short).
- Minimum rates of 6–8 A cost 2–3 kW of peak; 16 A costs 44 kW.
- Day types (observed rates), median reduction: Mon–Thu 59% (72 sessions), busy Fridays 58%, quiet Fridays 46% (32 sessions), weekends 33% (6 sessions).
- Per-day ranking optimized < equal sharing < uncontrolled: 296 of 297 weekdays. Day-to-day spread (IQR): LP 15 kW, equal sharing 64 kW, uncontrolled 21 kW (`results/figures/peak_distributions_observed.png`).
- App-user share can't be varied at JPL (~97% everywhere).

### 10.2 Two-stage stochastic cap (`two_stage.ipynb`, `results/two_stage/`)

Observed rates; $20/kW-month; λ = $1/kWh.
- Optimal cap **C\* = 98 kW** (~91st percentile of daily optimal peaks). Expected cost **$97.2/weekday in-sample, $98.4 out-of-sample**.
- Out-of-sample alternatives: mean-day plan (78 kW) $180.1; median-day (84 kW) $142.7; worst-case (113 kW) $107.6; wait-and-see $74.4.
- **EVPI $23.1/weekday; VSS $54.6/weekday** (VSS $206 at λ = $3).
- C\* rises from 64 kW (λ = $0.1) to the worst day's 113 kW (λ ≥ $30): a newsvendor-style quantile.
- Validation: all curves non-increasing and convex; grid optimum within 0.07 of the extensive form on a 15-day subset (inside the grid-resolution bound).

### 10.3–10.4 Online policies under uncertainty (`online_uncertainty.ipynb`, `results/online/`)

JPL, 297 weekdays, observed per-car rates; medians over days. Cost = $0.952 × daily peak + λ × unmet kWh (mean per weekday, λ = $1).

| Policy | Peak | Unmet | Cost |
|---|---|---|---|
| Offline LP (oracle) | 84 kW | 0% | $75 |
| Online LP, true departures (unknown arrivals only) | 119 kW | 0% | $107 |
| **Deterministic MPC** (driver's first stated departure) | 98 kW | **10.2%** | $189 |
| Deterministic MPC, bias-corrected (`robust_g0`) | 96 kW | 11.0% | $196 |
| Online LP, cautious estimate | 112 kW | 5.5% | |
| Deterministic MPC + 8 A / 12 A minimum progress | 105 / 130 kW | 3.0 / 0.95% | $130 (8 A) |
| Robust MPC, Γ = 0.25 / 0.5 / 0.75 / 1 / 1.5 | 107 / 117 / 124 / 133 / 144 kW | 6.6 / 4.0 / 2.5 / 1.6 / 0.7% | — / $148 / — / $138 / $136 |
| **Adaptive MPC** (K = 4) | **86 kW** | **7.2%** | **$155** |
| **Adaptive + robust** (Γ = 0.5) | **104 kW** | **3.6%** | **$135** |
| Equal sharing at the deterministic MPC's 98 kW | 98 kW | 3.5% | |
| Equal sharing, cap 1.0 / 1.2 / 1.4 / 1.6× oracle peak | 84 / 101 / 118 / 135 kW | 8.2 / 2.9 / 1.1 / 0.4% | — / $119 / **$117** / $125 |
| Uncontrolled | 214 kW | 0% | $184 |

- **Unknown arrivals cost peak** (84 → 119 kW with true departures); **wrong departures cost energy** (a peak-minimizer defers charging; 35% of drivers leave earlier than stated).
- **Robust:** the price of robustness is +48 kW of peak (Γ 0 → 1.5) for a 15× reduction in unmet energy. The robust curve stays above the equal-sharing curve; departure errors are heavy-tailed (per-driver σ ≈ 2.3 h).
- **Adaptive vs deterministic with the same estimate:** peak 96 → 86 kW and unmet 11.0 → 7.2%, each better on 85% of days. Value of adaptivity **$41/day at λ = $1** (34% of the gap to the oracle), $173/day at λ = $5 (31%).
- **Adaptive vs equal sharing:** adaptive (86 kW, 7.2%) sits on or slightly below the equal-sharing curve at that peak (interpolating equal sharing's 1.0× and 1.2× caps gives ~7.6% at 86 kW). It is the only optimization policy that reaches that curve. Adaptive + robust (104 kW, 3.6%) and the robust curve stay above it. On combined cost, equal sharing at 1.4× remains cheapest ($117/day).
- The gap between offline and every online policy is the value of better information, mainly about departures.

### 10.5 FINAL storyline (`notebooks/main_results.ipynb`, `results/final/`, `acn/run_final.py`)

JPL, 297 weekdays; per-car rates; 6 A minimum rate in every optimization policy; uncertain departures **and** energy; causal forecasts. Medians over days.

| Policy | Re-plan | Peak | Unmet | Cars short |
|---|---|---|---|---|
| Oracle (perfect information) | – | 86 kW | 0% | 0 |
| Deterministic MPC | 15 min / hourly | 94 / 106 kW | 10.2 / 10.3% | 19 / 23 |
| Robust MPC Γ = 0.5 / 1 / 1.5 | 15 min | 114 / 146 / 168 kW | 3.1 / 1.4 / 1.2% | 12 / 9 / 8 |
| Robust MPC Γ = 0.5 / 1 / 1.5 | hourly | 124 / 160 / 178 kW | 5.2 / 3.8 / 3.4% | |
| Adaptive MPC | 15 min / hourly | 90 / 96 kW | 8.9 / 11.7% | 18 / 25 |
| Adaptive + robust (Γ = 0.5) | 15 min / hourly | 109 / 116 kW | 2.6 / 5.3% | 11 / 19 |
| **Day-ahead two-stage cap + equal sharing** | once a day | **91 kW** | **4.8%** | 8 |
| Day-ahead robust cap (worst of 4) + equal sharing | once a day | 91 kW | 4.9% | 8 |
| Equal sharing, cap 1.0 / 1.2 / 1.4 × oracle (hindsight) | – | 86 / 104 / 121 kW | 7.0 / 2.4 / 0.9% | |
| Uncontrolled | – | 214 kW | 0% | 0 |

- **Perfect information (with 6 A):** 210 → 86 kW, −57.6% (95% CI 56.7–58.0%); ranking holds on 296/297 days (`sensitivity/jpl_observed_rmin_6A.csv`).
- **Paired comparisons** (same days):
  - adaptive vs deterministic (15 min): −3.7 kW, −0.7 points; lower peak on 69% of days.
  - every 15 min vs hourly (adaptive + robust): −4.1 kW; less unmet on 98% of days.
- **Day-ahead cap + equal sharing** sits below the equal-sharing curve with hindsight caps (~5.8% at 91 kW, interpolated). The learned cap is ~92 kW on all day types; it binds only on busy days.
- **Minimum-rate compliance** (share of cars ever behind the 6 A pace):
  - 0% for oracle, uncontrolled, equal sharing and day-ahead;
  - 5–11% for 15-min MPCs (under-forecast energy: the guarantee is relative to the believed need);
  - ~77% for hourly MPCs (late arrivals wait up to 45 min).
- **Monthly cap (two-stage, $8.83 tariff weight):** C\* = 102 kW, fully serves 95% of 2019 weekdays. Out of sample: 1.0 kWh/day unmet, 4.7% of days short; mean-day plan (78 kW): 106 kWh/day, 70% of days short.
- **Tariff context:** SCE's EV-specific rate (TOU-EV-8) currently has no demand charge, which is another reason to report peak in kW rather than dollars.

---

## 11. Status, open questions, next steps

**Done:** final single-storyline experiment (10.5) merging Janhavi's energy uncertainty; data pipeline and integrity tests; offline LP and baselines; sensitivity; two-stage cap; online simulation; deterministic, robust and adaptive MPC (following `plan.md` and the TA's advice); Caltech weekly mode; smoothing tie-break; literature review; report, slides and video-script drafts.

**Open before submission (Dec 7):**
- Team names and the video link in `report/report.md` and `report/slides.md` front matter.
- Edit the AI-use statement (report appendix) to reflect actual use.
- Raymond described a deterministic **MIP** in the TA meeting; ours is an LP and his model isn't in the repo. Decide which the report presents.
- Confirm literature [4]'s venue and authors.
- Merge this branch into `main` (brings in `plan.md`).

**Known limitations / untested choices:**
- Adaptive uses K = 4 only (K = 8 not tested) and equal weights.
- Adaptive scenarios cover arrivals only; present cars' departures are point estimates (or robust Γ = 0.5).
- Energy needs are known at plug-in in all online models.
- Per-car rates, μ/σ and the fallback dwell use the whole window (mild look-ahead).
- `dataset_EDA.ipynb` still has the sort bug (kept as the teammates' original).

**Future work (suggested order):**
1. Departure scenarios inside the adaptive model (sample each present car's departure from its driver's error history), so arrivals and departures are hedged jointly — the binding uncertainty.
2. K = 8 and similarity-weighted scenarios; a fitted inhomogeneous-Poisson scenario generator as a comparison.
3. Month-long horizon with time-of-use prices and the true monthly-max demand charge (D8's "max" objective).
4. Energy-request uncertainty; MIP minimum rate with ClipperCreek's discrete pilot signals; Caltech online results.

---

## 12. Gotchas

- `sort=-field` in the ACN API means **descending**.
- Use `load_clean(site)`, not `read_csv`, for cleaned data.
- Pin `pulp>=2.8,<3`: 4.x breaks the classic API. On Apple Silicon PuLP's bundled CBC fails ("Bad CPU type"); use HiGHS (`highspy`).
- DST days have 92 or 100 slots. Never assume `T = 96`.
- A session crossing the day boundary is counted (dropped) on the day it arrives.
- `notebooks/core_results.ipynb` uses **uniform** 6.656 kW rates; report headlines use **observed** rates (`sensitivity.ipynb`, `online_uncertainty.ipynb`, `*_observed.png` figures).
- Report/slides build with pandoc + xelatex; write ≥, ≈, ∈ as LaTeX math (the default font lacks those glyphs).
- The API token lives in `.env` (gitignored); data can be rebuilt without it (`--from-raw`).
