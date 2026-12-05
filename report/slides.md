---
title: "Charging Under Uncertainty"
subtitle: "Peak-minimizing EV scheduling at a workplace site — 15.C57 Term Project"
author: "TEAM NAMES"
date: "December 2026"
theme: "metropolis"
aspectratio: 169
header-includes:
  - \setbeamertemplate{navigation symbols}{}
---

# The problem

- A workplace site pays a **monthly demand charge on its peak power** ($\approx$ \$20/kW-month, SCE TOU-8)
- Uncontrolled charging: everyone plugs in at 7–8 am → **sharp morning peak**
- But cars stay parked **7–9 hours** and need far less time than that
- **Question:** how much can scheduling cut the peak, *and how much survives real-world uncertainty?*

# Data: ACN-Data (Caltech)

- 68,745 real sessions, 3 sites. Main: **JPL weekdays, Jan 2019 – Feb 2020**: 297 days, ~65 cars/day, 52 chargers
- For app users (97%): the driver's **stated departure**, given at plug-in
- Reality is messy:
  - stated departures: **39% off by >2 h**; 35% leave earlier than they said
  - cars charge at ~3.3 or ~6 kW, not the charger's 6.66 kW
  - arrivals are **not Poisson**: busy days mixed with quiet alternate Fridays (variance/mean = 5.7)

# Model: peak-minimizing LP

$$\min P \ \ \text{s.t.}\ \ \textstyle\sum_t r_{it}\Delta t = E_i,\quad 0\le r_{it}\le a_{it}p_i,\quad \sum_i r_{it}\le P$$

- 15-min slots; $a_{it}$ = fraction of slot plugged in (no rounding errors)
- $E_i$ = delivered energy; $p_i$ = each car's own rate, estimated from data
- ~70 cars × 96 slots, solved in 0.01 s (HiGHS)
- **Benchmarks:** uncontrolled · equal sharing of a site cap

# With perfect information: −58% peak

![](../results/figures/typical_day_profile_observed.png){width=85%}

Median weekday: **210 → 84 kW** (95% CI on the reduction: 58.1–59.2%); robust across sensitivity scenarios

# Every weekday tells the same story

![One dot per weekday: the peak each method needs to deliver all energy](../results/figures/peak_distributions_observed.png){width=100%}

# But an operator doesn't know the future

- Cars arrive unannounced; drivers leave earlier or later than stated
- We simulate each day **causally**: re-plan every 15 min with only what is known, and cars leave at their *actual* time
- Four policies, mapped to the course:

| | Knows | Course concept |
|---|---|---|
| Oracle LP | everything | wait-and-see |
| Deterministic MPC | present cars, stated departure | deterministic |
| Robust MPC | present cars, departure in an uncertainty set | L13–14 |
| Adaptive MPC | + scenarios of the rest of the day | L15 |

# Surprise: the naive optimizer loses to a simple rule

- Deterministic MPC: 98 kW peak, **10.2% of energy undelivered**
- Equal sharing at the same 98 kW: **3.5%**
- Why: minimizing the peak means **deferring** charging, and drivers who leave early go home short
- **Lesson:** optimization is only as good as its information

# Robust MPC: per-driver uncertainty sets

- Departure $d_i \ge \hat d_i - \Gamma\sigma_i$, with $\hat d_i$, $\sigma_i$ from **that driver's own history**
- Robust counterpart: plan to finish by the worst case in the set
- A budget across cars collapses to this, because no constraint couples two cars' departures

| $\Gamma$ | 0 | 0.5 | 1 | 1.5 |
|---|---|---|---|---|
| Peak (kW) | 96 | 117 | 133 | 144 |
| Unmet | 11.0% | 4.0% | 1.6% | 0.7% |

**Price of robustness:** +48 kW buys a 15× reduction in shortfall

# Adaptive MPC: anticipate the morning wave

- **Here-and-now:** this slot's rates (the same in every scenario)
- **Scenarios:** the rest of today, as it happened on the **4 most recent same weekdays** (past data only)
- **Wait-and-see:** future rates per scenario; minimize the expected peak + unmet penalty
- Why historical scenarios, not Poisson: the data rejects Poisson, and 4 weeks capture the busy/quiet-day mix
- vs deterministic MPC with the same departure estimate: **peak 96 → 86 kW** (oracle: 84), **unmet 11.0 → 7.2%**, better on 85% of days
- Value of adaptivity: **\$41/day**, closing a third of the gap to the oracle

# All policies on one chart

![Median over 297 JPL weekdays; lower-left is better](../results/figures/online_frontier_simple.png){height=86%}

# What the frontier tells us

- **Adaptive + robust** ($\Gamma=0.5$): 104 kW, 3.6% unmet, the best optimization policy
- **Equal sharing is still hard to beat** on combined cost: it never defers anyone
- Arrivals are handled well by adaptivity; **departures are the binding uncertainty**
- Next lever: departure *scenarios* inside the adaptive model, or better driver information

# Planning the monthly cap (two-stage stochastic)

- **Stage 1:** commit to a cap $C$ (demand charge). **Stage 2:** schedule each historical day under $C$, with an unmet penalty
- Solved exactly via convex recourse functions; validated against the extensive form
- Out of sample (Jan–Feb 2020), \$/weekday:

| Two-stage | Mean-day plan | Worst-day plan | Perfect info |
|---|---|---|---|
| **98.4** | 180.1 | 107.6 | 74.4 |

- VSS = \$55/day, EVPI = \$23/day

# What we tried that didn't work

- Trusting drivers' stated departures (10% unmet)
- No departure information at all (50% unmet)
- One fixed "cautious" shift for everyone (5.5% unmet, but a higher peak)
- Uniform 6.66 kW cars (overstated savings by ~9 points)
- Plain LP schedules (non-unique, erratic) → smoothing tie-break, same peak

# Recommendations

1. Don't deploy a peak-minimizer that trusts driver inputs
2. Hedge early departures: minimum-progress rate or robust sets. Equal sharing is a strong fallback
3. Use history twice: size the monthly cap (two-stage) and anticipate arrivals (adaptive)
4. Evaluate with realistic car rates and a causal simulation, not an oracle

# Next steps

- Hedge arrivals and departures jointly (departure distributions inside scenarios)
- Energy-request uncertainty
- Month-long horizon with time-of-use prices
- MIP with the chargers' discrete pilot signals
- Validate at Caltech

\vspace{1em}
Code and data: github.com/Raymode001/ev_charging_opti
