---
title: "Charging Under Uncertainty: Peak-Minimizing EV Scheduling at a Workplace Site"
subtitle: "15.C57 Optimization — Term Project Technical Report"
author: "Alex Groiser, Janhavi Deshpande, Raymond Gong — Video: VIDEO LINK"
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
We study how to schedule electric vehicle charging at a workplace charging site so that the site's **peak electricity demand** is minimized, while every driver still leaves with the energy they need. This is a “flattening the curve” problem, similar to the hospital capacity problem during Covid. This provides a more stabilized energy usage, not necessarily decreased energy usage. It reduces the stress on an energy source/center at a given time.  For instance, if every car charges at full power the moment it plugs in, the morning rush hour creates a sharp spike, although most cars stay parked 7–9 hours and need only a fraction of that time to charge.

The scheduling problem figures out which customers to prioritize based on their need for power (based on car charge), charging capacity of car, and predicted or scheduled time spent on charging. It uses real charging sessions to measure how much a planned schedule relative to an unscheduled session can improve on charging that starts as soon as a car plugs in.

We ask: **How far can scheduling lower the daily peak while ensuring each driver receives their specific energy demand? How much of that survives the uncertainty that can occur real-world scenarios?** Real world scenarios include:

- Cars arrive unannounced.
- Drivers leave earlier or later than stated on the scheduling app.
- Drivers ask for more energy than they actually need.

We measure success in kW of peak and % of energy not delivered. The real question is which policy holds up when the future is unknown: the setting of robust and adaptive optimization.

# Which data did we use?

**ACN-Data** [1]: Real sessions from Caltech's Adaptive Charging Network (68,745 sessions; API download). The optimization is run on the Jet Propulsion Lab (JPL) charging station (33,638 recorded sessions).

- **Main site:** The JPL garage on weekdays from January 2019 to February 2020: 297 days, with about 65 cars per weekday sharing 52 chargers.
- **Each session:** The plug-in and unplug times, the energy delivered and the driver ID. App users (97%) also enter, at plug-in, when they plan to leave and how much energy they want.

**The data is chaotic.** Drivers do not behave as they say they will. We measured three sources of uncertainty on these 297 days:

- **Departures:** 39% of stated departure times are off by more than 2 hours, and 35% of drivers leave *earlier* than they said.
- **Energy:** Drivers take a median of 0.62 of the energy they first request.
- **Arrivals:** Arrivals do not follow a Poisson process. The variance of daily arrivals is 5.4 times their mean, because busy days mix with quiet alternate Fridays. Within a day, arrivals before and after 9 am have a correlation of 0.59, so a quiet morning predicts a quiet afternoon.

Each car's maximum charging rate is estimated from its driver's history. Rates are bimodal (about 3.3 and 6 kW, set by the car's on-board charger), below the charger's 6.656 kW capacity per car.

Datacleaning was required. Times were converted to Pacific Time from UTC to avoid errors around daylight-saving changes. ID padding to make sure the ID format from the JPL dataset aligns with the other charging station dataets included in the ACN data. Hard flags were added during the cleaning process to flag data errors including duplicate session ID's, plugging in for zero or negative time, two sessions the same charger at the same plug-in time, and more energy than physically possible at 7 kW for the time plugged in.

Feature engineering was required. Columns engineered include: arrival_hour (when the car arrived), dwell_h (total time plugged in), charging_h (time until charging finished), idle_h (time plugged in after charing finished), avg_kw_dwell (average charging power over time intervals), local_date (when the car arrived), app_user (whether the driver entered a request in the app), and departure_error (actual departure minus stated departure). 



# How did we tackle the problem?

We build three types of main models. The first is the nominal problem with no uncertainity. The second considers various types of uncertainities and then incorporates them into a stage 1 and stage 2 decision (robust and adaptive optimization). The third model type finds the best possible schedule when the whole day is known in advance (perfect foresight).

## Core model: a linear program that minimizes the peak

The model decides how much power each car receives in every 15-minute slot of the day. Days run 03:00–03:00 in 15-minute slots ($\Delta t = 0.25$ h). The decision $r_{it}$ is car $i$'s average power in slot $t$; $a_{it}\in[0,1]$ is the fraction of the slot it is plugged in; $p_i$ is its maximum rate; $E_i$ its energy need.

$$
\min_{r,P}\ P\quad\text{s.t.}\quad \sum_i r_{it}\le P,\qquad \sum_t r_{it}\Delta t = E_i,\qquad 0\le r_{it}\le a_{it}p_i,
$$
$$
\sum_{s\le t} r_{is}\Delta t\ \ge\ \min\Big(E_i,\ r_{\min}\sum_{s\le t}a_{is}\Delta t\Big)\qquad(r_{\min}=6\text{ A}=1.25\text{ kW}).
$$

The last constraint is a minimum-progress guarantee, our continuous approximation of a minimum charging rate. By any moment, each car has received at least what charging at 6 A since plug-in would have delivered (or its full need), which protects drivers who leave early. It is needed: without it, 45% of cars fall behind that pace in the optimal schedule. It is *not* the hardware rule "off or at least 6 A in every slot": a car that is ahead of the pace may briefly charge below 6 A (4.9% of charging slots in the perfect-information schedule). Enforcing that rule exactly needs binary variables, i.e., a mixed-integer program (MIP).

**Benchmarks.** We compare against two simple rules that need no optimization:

- **Uncontrolled:** Every car charges at full power from the moment it plugs in.
- **Equal sharing:** The site has a power cap, split equally among the cars still charging.

| Modelling choice | Alternative | Why |
|---|---|---|
| Energy target = delivered kWh (what the car took) | Requested kWh | Requests are inflated (×1.6) and often exceed what the stay allows |
| Fractional slot availability $a_{it}$ | Rounding times to slots | Rounding made 4.3% of sessions infeasible |
| Per-car rate from data | 6.656 kW for all | Real cars are slower; uniform rates inflate the baseline peak by ~45 kW |
| LP with minimum *progress* | Semi-continuous MIP (off or at least 6 A) | Same service guarantee for early leavers; stays an LP (~0.01 s per day). Per-slot hardware minimum not enforced |

## Simulating reality

The LP above knows every arrival, departure and energy need in advance, so it is an oracle: the best any schedule could do. No operator has this information, so every other policy is simulated causally on each of the 297 days, replaying the day as it happened:

- **At each re-plan, the controller knows only:** The cars that have arrived, each driver's first stated departure, a forecast of their energy need (0.62 × request, or the historical mean without the app) and an estimate of each car's charging rate from that driver's past sessions.
- **Calibration:** All forecasts and per-driver statistics, including charging rates and the past days used for the day-ahead cap, use only sessions that ended before that day.
- **Reality:** Cars leave at their *actual* time, draw at most their *true* charging rate and take at most their *true* need. **Unmet energy** is what a car lacked when it left.

We compare four families of policies, each re-planned at different frequencies:

**Deterministic MPC** (model predictive control). At each re-plan, the controller re-solves the LP for the cars present, trusting their stated departures and forecast energy. It applies the first part of the plan and then repeats. It implicitly assumes no more cars will arrive.

**Robust MPC.** Instead of trusting each driver's inputs, the controller protects against them being wrong. Each car's departure and energy lie in an uncertainty set built from that driver's history:
$$d_i \ \ge\ \text{stated}_i + \mu_i - \Gamma\sigma_i,\qquad E_i\ \le\ E^f_i + \min(\Gamma,1)\,(E^{\text{req}}_i - E^f_i),$$
where $\mu_i,\sigma_i$ are the mean and standard deviation of the driver's past departure errors. Each energy constraint involves one car only, so the constraint-wise robust counterpart plans for the worst case in the set: finish earlier and plan for more energy. A budget across cars collapses to the same thing, since no constraint links two cars. $\Gamma$ sets the protection level.

**What if we know nothing about a driver?** The uncertainty set is personal only when the driver has enough history. Otherwise, the controller falls back on what it knows about the site as a whole. All of these statistics come from sessions that ended before the day being planned.

- **Departures:** A driver needs at least 5 past sessions with a stated departure to get their own $\mu_i, \sigma_i$. New or occasional drivers get the errors of all past drivers at the site instead: a mean of about +0.9 h and a standard deviation of about 3.0 h, wider than the typical regular driver's 2.3 h. Newcomers are therefore protected slightly more cautiously.
- **No stated departure:** A driver who does not use the app gets an estimated departure of their arrival time plus the median stay of cars that arrived in the same hour, with the site-level error around it.
- **Energy:** This set is not personalized for anyone. App users are forecast to take 0.62 of their request, with the full request as the worst case. Drivers without the app get the site's mean delivered energy, with its 95th percentile as the worst case.
- **Charging rate:** A driver with at least 3 past sessions gets their own rate estimate; everyone else gets the site median.

The protection level $\Gamma$ is the same for everyone; only the center and width of each driver's set change. On the 297 test days, 92% of sessions came from drivers with their own departure history, 97% included a stated departure and 94% had their own rate estimate.

**Adaptive MPC.** A two-stage stochastic program, re-solved at each re-plan, that leaves room for cars that have not arrived yet:

- **Here-and-now:** The charging rates for the current block, which are the same in every scenario.
- **Scenarios:** The rest of today as it actually unfolded on the **4 most recent same weekdays**, each equally likely.
- **Wait-and-see:** Each scenario's later charging rates, for cars already present and for that scenario's future arrivals.
- **Objective:** The expected peak plus a large penalty on unmet energy.

This is the "learn the rest-of-day demand from data" idea. The data rejects a memoryless (Poisson) arrival model (Section 2), so we use whole historical days, which keep the time-of-day profile and the busy/quiet-day mix. Four weeks are used because last week's same weekday alone is uncorrelated with today (−0.08), owing to the alternating Fridays.

**Re-planning cadence.** How often should the operator re-optimize?

- **Every 15 minutes:** The plan reacts to essentially every arrival or departure.
- **Hourly:** The plan is fixed for the hour, and cars arriving mid-hour wait for the next re-plan.
- **Day-ahead (once a day):** At 03:00 (stage 1), the operator commits to today's site power cap $C$, chosen by a two-stage model over the 4 most recent same weekdays: $\min_C\ c\,C + \lambda\,\overline{U}(C)$, where $\overline U(C)$ is the average unmet energy on those days under cap $C$. During the day (stage 2), $C$ is shared equally in real time, so no forecasts are needed. The weight $c/\lambda$ comes from the tariff (\$8.83/kW-month [OpenEI] ÷ 21 weekdays) against \$1 per undelivered kWh.

**Planning the monthly cap.** The same two-stage model works at the monthly level: the operator commits to one cap for the month (stage 1), then schedules each day under it (stage 2). It is solved exactly over 260 weekdays of 2019 and tested on January–February 2020.

# What are the key findings?

We first show what is possible with perfect information, then how much of it survives when the future is unknown.

## With perfect information, scheduling cuts the peak by 58%

![Site power on a typical weekday (79 cars). Bottom: cars plugged in.](../results/figures/final_typical_day.png){width=70%}

With the 6 A minimum-progress guarantee, the oracle lowers the median weekday peak **from 210 to 86 kW: −57.6% (95% CI 56.7–58.0%)**. Equal sharing needs a 166 kW cap to deliver all energy. The optimized schedule beats equal sharing, which beats uncontrolled charging, on 296 of 297 weekdays.

![Peak each method needs to deliver every car's energy, one dot per weekday. Circle = median; bar = middle 50% of days. Left clusters are quiet days.](../results/figures/final_peak_distributions.png){width=86%}

## Under real uncertainty

![Median daily peak vs median undelivered energy, 297 weekdays, re-planning every 15 minutes. Lower-left is better.](../results/figures/final_frontier.png){width=70%}

| Policy (re-plan every 15 min unless noted) | Peak (kW) | Unmet energy |
|---|---|---|
| Oracle (perfect information) | 86 | 0% |
| Deterministic MPC | 96 | 11.4% |
| Robust MPC, $\Gamma$ = 0.5 / 1 / 1.5 | 115 / 146 / 166 | 3.7 / 1.8 / 1.6% |
| Adaptive MPC | 92 | 10.6% |
| Adaptive + robust ($\Gamma=0.5$) | 110 | 3.3% |
| **Day-ahead two-stage cap + equal sharing** (plan once a day) | **91** | **4.9%** |
| Equal sharing, cap 1.0 / 1.2 / 1.4 × oracle peak (hindsight) | 86 / 104 / 121 | 7.0 / 2.4 / 0.9% |
| Uncontrolled | 214 | 0% |

**A naive optimizer fails.** Trusting stated departures and forecast energy, the deterministic MPC leaves 11.4% of energy undelivered. Minimizing the peak means *deferring* charging, and the deferred energy is lost when drivers leave early or need more than forecast.

**Robust optimization repairs it, at a price.** At $\Gamma=0.5$ unmet energy falls to 3.7% for +19 kW of peak; larger $\Gamma$ buys little more. This is the price of robustness.

**Adaptive optimization helps a little on its own and more combined.**

- **Alone:** Anticipating the rest of the day's arrivals lowers the peak by 2.3 kW compared with the deterministic MPC on the same day (lower peak on 67% of days). Unmet energy is about the same (−0.1 points).
- **With robust departures and energy ($\Gamma=0.5$):** It reaches 110 kW and 3.3% unmet, the best real-time optimizer.

**Re-planning frequency matters.**

![Re-planning cadence: once a day, hourly (faded), every 15 minutes (solid).](../results/figures/final_cadence.png){width=92%}

Moving from every 15 minutes to hourly costs 6–13 kW of median peak and up to 3 points of unmet energy, because cars arriving mid-hour wait and the plan reacts late to early departures. For adaptive + robust, re-planning every 15 minutes delivers more energy on 99% of days.

**The best policy uses optimization to *plan*, not to micro-manage.** The day-ahead cap, chosen by the two-stage model from the last 4 same weekdays and then shared equally, reaches **91 kW with 4.9% unmet**. It lies *below* equal sharing's curve even though those caps were set in hindsight: about 5.7% unmet at the same peak. The learned cap covers a busy day (median 93 kW, also on quiet Fridays, because recent Fridays include busy ones), so it binds only when it matters. Equal sharing never defers anyone, so early departures cannot catch it out.

## Planning the monthly cap

With the tariff weight, the two-stage cap is **102 kW**, which fully serves 95% of 2019 weekdays. Out of sample (January–February 2020), it leaves 1.0 kWh per day undelivered and falls short on 4.7% of days. Planning for the **average** day (78 kW) leaves 106 kWh per day undelivered and falls short on 70% of days. Covering the **worst** day costs 113 kW. The optimal cap is a high quantile of the daily-peak distribution, as in a newsvendor problem.

# Related work

- **Data and system:** ACN-Data [1] and the Adaptive Charging Network [2, 3] introduced the data and an MPC scheduler that is deployed in practice.
- **Online scheduling:** Reference [4] studies online LPs for EV charging.
- **Uncertain departures:** Scenario-based methods handle them [5, 6].
- **Demand charges:** Two-stage stochastic programs for demand charges appear in [7, 8].
- **Our contribution:** We compare deterministic, robust and adaptive formulations, and re-planning cadences, in **one causal simulation on 297 real days**, with forecasts calibrated only on past data. We show that the gains under uncertainty come mostly from planning the cap from history.

# What is the impact?

1. **Do not deploy a peak-minimizer that trusts driver inputs.** It leaves about 11% of energy undelivered.
2. **Learn the day's cap from recent same weekdays, then share it fairly.** It is simple, needs no driver inputs during the day, and reached 91 kW with 4.9% unmet, 57% below uncontrolled charging. 87% of drivers leave fully charged; those who don't still receive about 80% of their energy (median shortfall 4.9 kWh). The cap is a single, explainable number per day; raising it trades a little capacity for fewer shortfalls.
3. **If optimizing in real time, add robustness and re-plan often.** Adaptive + robust, every 15 minutes: 110 kW, 3.3%.
4. **Size the monthly contract with a two-stage model, not the average day.** 102 kW instead of 78 kW avoids shortfalls on 70% of days.

# Limitations

- **Energy target:** The energy target is what each car actually took, which may be less than its driver wanted (it is capped by the stay, the car and ACN's own scheduler).
- **Minimum rate:** The minimum-rate constraint is a progress guarantee, not a per-slot hardware minimum.
- **Scope:** We study a single site (JPL), on weekdays only, before COVID.

# If we had another week

- Model electricity-price uncertainty, charger derating and supply cuts (these need synthetic data).
- Add departure scenarios inside the adaptive model.
- Validate the policies on the Caltech campus garage.
- Model the discrete (MIP) pilot signals of some chargers.

# References {-}

[1] Z. J. Lee, T. Li, S. H. Low. ACN-Data: Analysis and Applications of an Open EV Charging Dataset. *ACM e-Energy*, 2019.
[2] Z. J. Lee et al. Large-Scale Adaptive Electric Vehicle Charging. *IEEE SmartGridComm*, 2018.
[3] Z. J. Lee et al. Adaptive Charging Networks: A Framework for Smart Electric Vehicle Charging. *IEEE Trans. Smart Grid* 12(5), 2021.
[4] Optimal Online Adaptive Electric Vehicle Charging. Caltech, 2017 (authors and venue to confirm).
[5] N. Tucker, G. Cezar, M. Alizadeh. Real-Time EV Smart Charging at Workplaces: A Real-World Case Study. arXiv:2203.06847, 2022.
[6] A. Puech et al. Controlling Large EV Charging Stations via User Behavior Modeling and Stochastic Programming. *IEEE ISGT Europe*, 2024.
[7] Z. J. Lee, J. Z. F. Pang, S. H. Low. Pricing EV Charging Service with Demand Charge. *Electric Power Systems Research* 189, 2020.
[8] L. Chen, L. He, Y. Zhou. An Exponential Cone Programming Approach for Managing Electric Vehicle Charging. *Operations Research* 72(5), 2024.
[OpenEI] SCE TOU-8 Option E, OpenEI Utility Rate Database, record 5c802c755457a3773e4b0dbc.

# Appendix: AI use statement and reproducibility {-}

**AI use (DRAFT — team to edit).** We used an AI assistant (Claude, Anthropic) for:

- Data download and cleaning code.
- Implementing and testing the optimization models from our formulations.
- Figures.
- Literature search.
- Drafting text, which we reviewed and edited.

The team made all modelling decisions and verified the results.

**Reproducibility.** github.com/Raymode001/ev_charging_opti (branch `full-project-with-raw-data`). `python -m acn.run_final` reproduces Section 4.2; `notebooks/main_results.ipynb` builds every figure; `python -m pytest` runs the tests.
