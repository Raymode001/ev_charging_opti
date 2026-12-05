---
title: "Charging Under Uncertainty: Peak-Minimizing EV Scheduling at a Workplace Site"
subtitle: "15.C57 Optimization — Term Project Technical Report (DRAFT)"
author: "TEAM NAMES — Video: VIDEO LINK"
date: "December 2026"
geometry: margin=0.9in
fontsize: 11pt
colorlinks: true
numbersections: true
header-includes:
  - \usepackage{booktabs}
  - \usepackage{float}
  - \floatplacement{figure}{H}
---

# Which problem did we address?

Workplace charging sites pay a monthly *demand charge* on their peak power and have to be wired for that peak. If every car charges at full power on arrival ("uncontrolled"), the morning arrival wave produces a sharp peak. Yet most cars stay parked for 7–9 hours and need only a fraction of that time to charge.

We ask: **how far can scheduling lower the site's daily peak while every driver still leaves with their energy, and how much of that survives the uncertainty of real operations?** Real operations mean drivers who leave earlier or later than they said, and cars whose arrival the scheduler cannot see in advance.

The decision-maker is a site operator (fictional client: a large employer). Their choices are a charging policy and the power cap they commit to.

# Why does it matter?

Peak power drives the bill (about \$20/kW-month under SCE's TOU-8 demand charge) and the cost of transformers and wiring. Smart charging is deployed in practice: Caltech's Adaptive Charging Network runs at more than 100 sites [3]. But the question is not "can an optimizer find a lower peak?" (with perfect foresight, trivially yes). It is **which policy holds up when the future is unknown**. That is the setting of robust and adaptive optimization (L13–L15).

# Which data did we use?

**ACN-Data** [1]: real charging sessions from Caltech, JPL and an office site. We downloaded all 68,745 sessions through the API.

**Fields used:**

- plug-in and unplug times;
- energy delivered;
- charger and driver IDs;
- for app users (97% at JPL), the driver's **stated departure time** and requested energy, recorded at plug-in.

**Main dataset:** JPL weekdays, Jan 2019 – Feb 2020 (pre-COVID; 297 weekdays with at least 5 sessions; about 65 sessions per weekday on 52 chargers). Caltech is the second site.

**Data issues we found and handled:**

- a 106-day outage (Aug–Nov 2020);
- the COVID collapse;
- a DC fast charger (excluded);
- unpadded site/cluster IDs in Oct 2018;
- requested energy about 1.6× what was actually delivered.

28 automated checks confirm that the raw API data, flattened sessions and cleaned data agree.

**Facts that shaped the model:**

- **Stated departures are noisy.** Actual minus stated departure has a median of +0.5 h and an interquartile range of [−0.5, +2.1] h. 35% of drivers leave earlier than they said, and 39% of estimates are off by more than 2 h.
- **Cars are slower than the charger.** Per-driver charging rates are bimodal, at about 3.3 and 6 kW (the car's own on-board charger), against the charger's 6.656 kW (32 A × 208 V).
- **Arrivals are not Poisson.** Daily arrivals have variance/mean = 5.7: busy days (about 73 cars) mix with quiet alternate Fridays and holidays (about 30). Within busy days the ratio is 0.34, more regular than Poisson. Only midday arrivals look Poisson (ratio about 1).

# How did we tackle the problem?

## Core model: offline peak minimization (LP)

The day (03:00–03:00, the quietest hour) is split into 15-minute slots $t$ of length $\Delta t = 0.25$ h.

| Symbol | Meaning |
|---|---|
| $E_i$ | energy target of car $i$: its delivered energy |
| $p_i$ | max rate of car $i$ |
| $a_{it}\in[0,1]$ | fraction of slot $t$ during which car $i$ is plugged in |
| $r_{it}$ | **decision:** average power to car $i$ in slot $t$ |

$$
\min_{r,P}\ P \quad \text{s.t.}\quad \sum_t r_{it}\Delta t = E_i\ \ \forall i,\qquad 0 \le r_{it} \le a_{it}p_i\ \ \forall i,t,\qquad \sum_i r_{it} \le P\ \ \forall t.
$$

It is an LP: about 70 cars × 96 slots, solved in about 0.01 s with HiGHS. An optional **minimum-progress** constraint, $\sum_{s\le t} r_{is}\Delta t \ge \min(E_i,\ r_{\min}\sum_{s\le t} a_{is}\Delta t)$, guarantees a minimum charging rate and keeps the problem linear.

**Benchmarks** (implementable without optimization):

- **uncontrolled:** full power from plug-in;
- **equal sharing:** a site cap split equally among cars still charging, with unused shares redistributed.

## Modelling choices and why

| Choice | Alternatives | Why we chose it |
|---|---|---|
| Energy target = delivered kWh | Requested kWh | Requests exceed physical maximum for ~23% of sessions and are inflated ~1.6×; delivered energy is defined for all sessions and feasible by construction |
| Fractional slot availability $a_{it}$ | Rounding plug-in/unplug to slots | Rounding inward made 4.3% of sessions infeasible; outward allows charging absent cars |
| Per-car max rate from data | 6.656 kW for all | Real cars are slower; the uniform assumption overstates the baseline peak (254 vs 210 kW) |
| LP, not MIP | Integer on/off charging | Continuous pilot signals (6–32 A) are allowed by the hardware; minimum rate handled as progress constraint |
| 03:00 day boundary | Midnight | Fewest sessions crossing the boundary (0.2% vs 1.4%) |
| Uncertainty in departures | Also in energy | Isolates one effect; energy requests are too inflated to be a meaningful forecast |

## Adding reality: the online simulator

The offline LP knows every arrival and departure in advance, so it is an **oracle**. To evaluate realistic policies we simulate each day causally:

- every 15 minutes the controller sees only cars that have arrived, their remaining energy, and the driver's **first** stated departure;
- it re-optimizes and applies the current slot's rates (model predictive control);
- cars leave at their **actual** time, and whatever they have not received is **unmet energy**.

The four policies under uncertainty:

**Deterministic MPC** ("assume no more cars will come"). It solves the LP above over the rest of the day for the cars present, trusting their stated departures. A small penalty on late charging breaks ties toward charging early.

**Robust MPC** (L13–L14). Each car's departure lies in an uncertainty set
$$\mathcal{U}_i = \{d_i \ge \hat d_i - \Gamma\sigma_i\},\qquad \hat d_i = \text{stated}_i + \mu_i,$$
where $\mu_i$ and $\sigma_i$ are the mean and standard deviation of *that driver's* historical errors (site-level values for drivers with fewer than 5 past sessions).

- **Robust counterpart.** Each energy constraint involves only its own car's departure, and leaving later only helps. So the robust counterpart plans every car to finish by $\hat d_i - \Gamma\sigma_i$.
- **Why not a budget of uncertainty across cars.** It would not reduce conservatism here: no constraint couples two cars' departures, so constraint-wise robustness picks each car's own worst case.
- **The protection level** $\Gamma$ traces the price of robustness.

**Adaptive MPC** (L15, following our team plan and the TA's recommendation). Re-solved every 15 minutes as a two-stage stochastic program:

- **Here-and-now** $x_i$: this slot's rates, the same in every scenario.
- **Scenarios** $s=1..K$: the rest of today as it actually unfolded on the $K=4$ most recent same weekdays. This uses past data only, with equal probability.
- **Wait-and-see**: each scenario's future rates, for present cars and for that scenario's future arrivals.

$$
\min\ \frac1K\sum_s\Big(P^s + M\!\!\sum_{\text{cars}}\! u^s\Big)\ \ \text{s.t.}\ \ x_i\Delta t + \sum_{\tau>t} y^s_{i\tau}\Delta t + u^s_i = E^{\text{rem}}_i,\ \ \sum_i x_i \le P^s,\ \ \sum_i y^s_{i\tau} + \sum_j z^s_{j\tau} \le P^s\ \ \forall s,\tau.
$$

- **Why historical scenarios rather than a fitted Poisson arrival process.** The data rejects a single-rate Poisson model (Section 3). Historical days keep the time-of-day profile, the busy/quiet day mix, and the joint distribution of each arrival's time, dwell and energy.
- **Why $K=4$ weeks.** Last week's same weekday alone has *zero* correlation with today (−0.08), because of alternating quiet Fridays. Four weeks mix both day types in their real proportion.
- **Variant: adaptive + robust.** Present cars get the robust ($\Gamma=0.5$) departure.

**Planning level: two-stage stochastic site cap.** Separately, an operator commits to a monthly cap $C$ before knowing which days will come (stage 1), then schedules each day under it with an unmet-energy penalty $\lambda$ (stage 2). We solve it exactly by sample average approximation over 260 historical weekdays of 2019. Each day's recourse function $U_s(C)$ is convex and piecewise linear, so we tabulate it once and minimize in one dimension. A test shows this matches the extensive-form LP. Evaluation is out of sample on Jan–Feb 2020.

# What are the key findings?

## With perfect information, scheduling cuts the peak by ~60%

![Typical weekday (79 cars, observed per-car rates): uncontrolled 199 kW vs LP 83 kW. Bottom: cars plugged in.](../results/figures/typical_day_profile_observed.png){width=72%}

With observed per-car rates, the oracle LP lowers the median weekday peak **from 210 to 84 kW: −58.5% (95% CI 58.1–59.2%)**. Equal sharing needs a 166 kW cap to deliver all energy. Reductions hold across assumptions: 49–67% for charger limits of 3.3–6.656 kW, and 63% at Caltech. A 6–8 A minimum-rate guarantee costs only 2–3 kW of peak.

![Daily peak each method needs to deliver 100% of energy, one dot per weekday (297 JPL weekdays, observed car rates). Circle = median, bar = middle 50% of days. The left-hand clusters are quiet days (alternate Fridays, holidays). For equal sharing, the peak is the smallest site cap at which it delivers everything.](../results/figures/peak_distributions_observed.png){width=88%}

The ranking is not just an average: optimized < equal sharing < uncontrolled holds on **296 of 297 weekdays**. Equal sharing is also the least predictable. The middle 50% of days spans 64 kW, against 15 kW for the optimized schedule and 21 kW for uncontrolled charging. Without a plan, the cap it needs depends on who happens to show up.

## Under real uncertainty, a naive optimizer is worse than a simple rule

![Peak vs undelivered energy across policies (median over 297 JPL weekdays). Lower-left is better.](../results/figures/online_frontier_simple.png){width=66%}

| Policy | Information | Peak (kW) | Unmet energy |
|---|---|---|---|
| Oracle (offline LP) | Perfect | 84 | 0% |
| Deterministic MPC | Stated departures, no future arrivals | 98 | 10.2% |
| Deterministic MPC, bias-corrected ($\Gamma=0$) | Same estimate as adaptive | 96 | 11.0% |
| Equal sharing, same 98 kW cap | None | 98 | 3.5% |
| Robust MPC, $\Gamma = 0.5$ / $1$ / $1.5$ | Uncertainty sets | 117 / 133 / 144 | 4.0 / 1.6 / 0.7% |
| **Adaptive MPC** (4 scenarios) | Scenarios + bias-corrected departures | **86** | **7.2%** |
| **Adaptive + robust** ($\Gamma=0.5$) | Scenarios + uncertainty sets | **104** | **3.6%** |
| Uncontrolled | None | 214 | 0% |

**Not knowing future arrivals costs peak.** With true departures but unseen arrivals, the peak rises from 84 to 119 kW.

**Trusting stated departures costs energy.** A peak-minimizing optimizer *defers* charging, so drivers who leave early go home short. At the same peak, it leaves three times more energy undelivered than equal sharing.

**Robust protection helps, with a clear price of robustness.** Raising $\Gamma$ from 0 to 1.5 cuts unmet energy from 11% to 0.7%, while the peak rises from 96 to 144 kW. It stays slightly behind equal sharing, because departure errors are heavy-tailed. The best hedge we found is the minimum-progress rate (8 A: 105 kW, 3.0%). It is itself a robust constraint over the *widest* uncertainty set: every possible departure time.

**Adaptive optimization recovers most of the cost of unknown arrivals.** We compare it with the deterministic MPC that uses the same departure estimate.

- The median peak falls from 96 to **86 kW**, within 2 kW of the oracle. Unmet energy falls from 11.0% to 7.2%.
- Each improvement holds on 85% of the 297 days.
- Scoring each day at the demand charge plus $\lambda=\$1$/kWh of shortfall, adaptivity is worth **\$41/day**, and closes 34% of the gap between the deterministic MPC and the oracle (31% at $\lambda=\$5$).
- Combining adaptive scenarios with robust departures ($\Gamma=0.5$) gives the best optimization policy: 104 kW with 3.6% unmet. At the same $\Gamma$, that is 13 kW below robust alone.

Equal sharing still has the lowest combined cost (\$117/day at a cap of 1.4× the oracle peak). **The remaining weakness is not arrivals but departures:** an optimizer that delays charging is exposed whenever drivers leave early. Closing that gap needs better departure information, or departure scenarios inside the adaptive model.

## Planning the cap: value of the stochastic solution

At \$20/kW-month and $\lambda=\$1$/kWh, the two-stage cap is 98 kW, the 91st percentile of daily optimal peaks. Out of sample it costs **\$98.4 per weekday**, against \$180.1 when planning for the mean day, \$107.6 for the worst day, and \$74.4 for the perfect-information bound. That gives VSS = \$55/day and EVPI = \$23/day. As $\lambda$ grows, the optimal cap moves from "typical day" to "worst day", as in a newsvendor problem.

# What is the impact?

Recommendations to the operator:

1. **Do not deploy a pure peak-minimizer that trusts driver inputs.** It produces the lowest-looking peak but leaves about 10% of energy undelivered.
2. **Any optimizer must hedge against early departures.** A minimum-progress guarantee or robust departure sets turn optimization from a liability into a gain. Equal sharing is a strong, simple fallback.
3. **Use historical data in two places:** to size the monthly cap (two-stage: \$55/day better than planning for an average day), and to anticipate the morning wave (adaptive MPC: −10 kW peak and a third less unmet energy than the deterministic MPC).
4. **Report results with realistic car rates.** Assuming every car draws the charger's maximum overstates savings by about 9 points.

# If we had another week

- Per-driver departure *distributions* inside the adaptive scenarios, so arrivals and departures are hedged jointly.
- Energy-request uncertainty.
- Month-long horizons with time-of-use prices and the true monthly-max demand charge.
- The semi-continuous (MIP) minimum rate with the chargers' discrete pilot signals.
- Validation at Caltech.

# References {-}

[1] Z. J. Lee, T. Li, S. H. Low. ACN-Data: Analysis and Applications of an Open EV Charging Dataset. *ACM e-Energy*, 2019.
[2] Z. J. Lee et al. Large-Scale Adaptive Electric Vehicle Charging. *IEEE SmartGridComm*, 2018.
[3] Z. J. Lee et al. Adaptive Charging Networks: A Framework for Smart Electric Vehicle Charging. *IEEE Trans. Smart Grid* 12(5), 2021.
[4] Z. J. Lee, J. Z. F. Pang, S. H. Low. Pricing EV Charging Service with Demand Charge. *Electric Power Systems Research* 189, 2020.
[5] L. Chen, L. He, Y. Zhou. An Exponential Cone Programming Approach for Managing Electric Vehicle Charging. *Operations Research* 72(5), 2024.
[6] A. Puech et al. Controlling Large EV Charging Stations via User Behavior Modeling and Stochastic Programming. *IEEE ISGT Europe*, 2024.
[7] N. Tucker, G. Cezar, M. Alizadeh. Real-Time EV Smart Charging at Workplaces: A Real-World Case Study. arXiv:2203.06847, 2022.

# Appendix: AI use statement and reproducibility {-}

**AI use (DRAFT — team to edit to reflect actual use).** We used an AI assistant (Claude, Anthropic) for:

- data download and cleaning code;
- implementation and testing of the optimization models from our formulations;
- figure generation;
- literature search;
- drafting text, which we reviewed and edited.

All modelling decisions were discussed and approved by the team, and results were verified by automated tests and by the team.

**Reproducibility.** Code, data and executed notebooks are at github.com/Raymode001/ev_charging_opti (branch `full-project-with-raw-data`). `python -m pytest` runs 84 tests, including 28 data-integrity checks.
