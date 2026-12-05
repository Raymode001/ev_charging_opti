---
title: "Charging Under Uncertainty: Peak-Minimizing EV Scheduling at a Workplace Site"
subtitle: "15.C57 Optimization — Term Project Technical Report"
author: "Alex Groiser, Janhavi Deshpande, Raymond Gong — Video: VIDEO LINK"
date: "December 2026"
geometry: margin=0.85in
fontsize: 11pt
colorlinks: true
numbersections: true
header-includes:
  - \usepackage{booktabs}
  - \usepackage{float}
  - \floatplacement{figure}{H}
---

# Which problem did we address?
We study how to schedule electric vehicle charging at a workplace charging site so that the site's **peak electricity demand** is minimized, while every driver still leaves with the energy they need. This is a “flattening the curve” problem, similar to the hospital capacity problem during Covid. The goal is a flatter load, not less energy: the same energy spread over more hours puts less stress on the grid connection at any one time. For instance, if every car charges at full power the moment it plugs in, the morning rush hour creates a sharp spike, although most cars stay parked 7–9 hours and need only a fraction of that time to charge.

The schedule decides how fast each car charges in every 15-minute slot, based on how much energy it needs, its maximum charging rate and how long it stays plugged in. Using real charging sessions, we measure how much such a schedule improves on charging that starts as soon as a car plugs in.

We ask: **How far can scheduling lower the daily peak while ensuring each driver receives their specific energy demand? How much of that reduction remains when the operator does not know the future?** In practice:

- Cars arrive unannounced.
- Drivers leave earlier or later than stated on the scheduling app.
- Drivers ask for more energy than they end up taking.

We judge each policy on two numbers: its peak in kW and the share of drivers' energy it fails to deliver. To handle the uncertainty, we use robust and adaptive optimization.

# Which data did we use?

**ACN-Data** [1]: Real sessions from Caltech's Adaptive Charging Network: 68,745 sessions across three sites, downloaded through the ACN API. We run the optimization on the Jet Propulsion Laboratory (JPL) garage (33,638 recorded sessions).

- **Main site:** The JPL garage on weekdays from January 2019 to February 2020: 297 days, with about 65 cars per weekday sharing 52 chargers.
- **Each session:** The plug-in and unplug times, the energy delivered and the driver ID. App users (97%) also enter, at plug-in, when they plan to leave and how much energy they want.

**The data is chaotic.** Drivers do not behave as they say they will. We measured three sources of uncertainty on these 297 days:

- **Departures:** 39% of stated departure times are off by more than 2 hours, and 35% of drivers leave *earlier* than they said.
- **Energy:** Drivers take a median of 0.62 of the energy they first request.
- **Arrivals:** Arrivals do not follow a Poisson process. The variance of daily arrivals is 5.4 times their mean, because busy days mix with quiet alternate Fridays. Across days, the number of arrivals before 9 am and the number after 9 am have a correlation of 0.59, so a quiet morning predicts a quiet afternoon.

Each car's maximum charging rate is estimated from its driver's history. Rates are bimodal (about 3.3 and 6 kW, set by the car's on-board charger), both below the charger's 6.656 kW limit per car.

Data cleaning was required. Times were converted from UTC to Pacific time, accounting for daylight-saving changes, so that every day starts at 03:00 local time. Site and cluster IDs were zero-padded, because some Caltech rows stored them without leading zeros, so that ID formats match across the ACN datasets. We flagged likely data errors: duplicate session IDs, plugging in for zero or negative time, two sessions on the same charger at the same plug-in time, and more energy than physically possible at 7 kW for the time plugged in.

We engineered these columns: arrival_hour (when the car arrived), dwell_h (total time plugged in), charging_h (time until charging finished), idle_h (time plugged in after charging finished), avg_kw_dwell (energy delivered divided by the total time plugged in), local_date (the local date of arrival), app_user (whether the driver entered a request in the app), and departure_error (actual departure minus stated departure).

# How did we tackle the problem?

We first find the best possible schedule when the whole day is known in advance (perfect foresight). No operator can achieve it, but it gives the lowest possible peak, against which every realistic policy is compared. We then add uncertainty. Robust optimization protects the plan against wrong driver inputs. Adaptive (two-stage) optimization splits decisions into a stage 1 made now and a stage 2 made once more is known.

## Core model: a linear program that minimizes the peak

The model decides how much power each car receives in every 15-minute slot of the day. Days run from 03:00 to 03:00 in 15-minute slots ($\Delta t = 0.25$ h). The decision $r_{it}$ is car $i$'s average power in slot $t$; $a_{it}\in[0,1]$ is the fraction of the slot it is plugged in; $p_i$ is its maximum rate; $E_i$ its energy need.

$$
\begin{aligned}
\min_{r,P}\quad & P \\
\text{s.t.}\quad & \sum_i r_{it} \le P && \forall t \\
& \sum_t r_{it}\,\Delta t = E_i && \forall i \\
& 0 \le r_{it} \le a_{it}\,p_i && \forall i,t \\
& \sum_{s\le t} r_{is}\,\Delta t \ \ge\ \min\Big(E_i,\ r_{\min}\sum_{s\le t}a_{is}\,\Delta t\Big) && \forall i,t \qquad (r_{\min}=6\text{ A}=1.25\text{ kW})
\end{aligned}
$$

The last constraint is a minimum-progress guarantee, our continuous approximation of a minimum charging rate. By any moment, each car must have received at least the energy it would have got by charging at 6 A (1.25 kW at 208 V) since it plugged in, or its full need if that is smaller. We call this the 6 A pace. Without it, 45% of cars fall behind the 6 A pace in the optimal schedule. 

**Benchmarks.** We compare against two simple rules that need no optimization:

- **Uncontrolled:** Every car charges at full power from the moment it plugs in.
- **Equal sharing:** The site has a power cap, split equally among the cars still charging.

| Modelling choice | Alternative | Why |
|---|---|---|
| Energy target = delivered kWh (what the car took) | Requested kWh | Requests are inflated (×1.6) and often exceed what the stay allows |
| Fractional slot availability $a_{it}$ | Rounding times to slots | Rounding made 4.3% of sessions infeasible |
| Per-car rate from data | 6.656 kW for all | Real cars are slower; uniform rates inflate the baseline peak by ~45 kW |
| LP with minimum progress | Semi-continuous MIP | Same service guarantee for early leavers; stays an LP (~0.01 s per day). Per-slot hardware minimum not enforced |

## Simulating reality

The LP above knows every arrival, departure and energy need in advance, so it is an oracle: the best any schedule could do. No operator has this information. Our simulation of reality works as follows:

- **At each re-plan, the controller knows only:** The cars that have arrived, each driver's first stated departure, a forecast of their energy need (0.62 × request, or the historical mean without the app) and an estimate of each car's charging rate from that driver's past sessions.
- **Calibration:** All forecasts and per-driver statistics, including charging rates and the past days used for the day-ahead cap, use only sessions that ended before that day.
- **Reality:** Cars leave at their actual time, draw at most their *true* charging rate and take at most their true need. Unmet energy is what a car lacked when it left.

We compare four families of policies. The first three re-plan during the day, every 15 minutes or every hour; the day-ahead cap (below) plans once a day.

**Deterministic MPC** (model predictive control). At each re-plan, the controller re-solves the LP for the cars present, trusting their stated departures and forecast energy. It applies the first part of the plan and then repeats. It implicitly assumes no more cars will arrive.

**Robust MPC.** Instead of trusting each driver's inputs, the controller protects against them being wrong. Each car's departure and energy lie in an uncertainty set built from that driver's history:
$$
\begin{aligned}
d_i &\ \ge\ \text{stated}_i + \mu_i - \Gamma\sigma_i \\
E_i &\ \le\ E^f_i + \min(\Gamma,1)\,(E^{\text{req}}_i - E^f_i)
\end{aligned}
$$
where $\mu_i,\sigma_i$ are the mean and standard deviation of the driver's past departure errors. Each departure and energy constraint involves one car only, so the constraint-wise robust counterpart plans for the worst case in the set: finish earlier and plan for more energy. $\Gamma$ sets how much uncertainty the plan protects against.

**What if we know nothing about a driver?** The uncertainty set is personal only when the driver has enough history. Otherwise, the controller falls back on what it knows about the site as a whole. All of these statistics come from sessions that ended before the day being planned.

- **Departures:** A driver needs at least 5 past sessions with a stated departure to get their own $\mu_i, \sigma_i$. New or occasional drivers get the errors of all past drivers at the site instead: a mean of about +0.9 h and a standard deviation of about 3.0 h, wider than the typical regular driver's 2.3 h. Newcomers therefore get a wider safety margin.
- **No stated departure:** A driver who does not use the app gets an estimated departure of their arrival time plus the median stay of cars that arrived in the same hour, with the site-level error around it.
- **Energy:** This set is not personalized for anyone. App users are forecast to take 0.62 of their request, with the full request as the worst case. Drivers without the app get the site's mean delivered energy, with its 95th percentile as the worst case.
- **Charging rate:** A driver with at least 3 past sessions gets their own rate estimate; everyone else gets the site median.

$\Gamma$ is the same for everyone; only the center and width of each driver's set change. On the 297 test days, 92% of sessions came from drivers with their own departure history, 97% included a stated departure and 94% had their own rate estimate.

**Adaptive MPC.** A two-stage stochastic program, re-solved at each re-plan, that leaves room for cars that have not arrived yet:

- **Here-and-now:** The charging rates for the current block, which are the same in every scenario.
- **Scenarios:** The rest of today as it actually unfolded on the 4 most recent same weekdays, each equally likely.
- **Wait-and-see:** Each scenario's later charging rates, for cars already present and for that scenario's future arrivals.
- **Objective:** The expected peak plus a large penalty on unmet energy.

The scenarios learn the rest of the day's demand from data. The data rejects a memoryless (Poisson) arrival model, so we use whole historical days, which keep the time-of-day profile and the busy/quiet-day mix. 

**Similarity-weighted scenarios.** The 4 past weekdays do not have to be equally likely. A quiet morning predicts a quiet afternoon, so this variant keeps the same 4 days but re-weights them at every re-plan by how closely each one resembled today so far:

- **Similarity:** It compares the cars that have arrived, the energy they requested and the stays they stated, which are all known at plug-in.
- **Weights:** A day that looks more like today counts more (a Gaussian kernel on the distance), and the weights are normalized to probabilities. Before the first car arrives, the 4 days are equally likely.

**Re-planning cadence.** How often should the operator re-optimize?

- **Every 15 minutes:** The plan reacts within 15 minutes to every arrival or departure.
- **Hourly:** The plan is fixed for the hour, and cars arriving mid-hour are included in the next re-plan.
- **Day-ahead (once a day):** The operator commits to today's site power cap $C$, chosen by a two-stage model over the 4 most recent same weekdays: $\min_C\ c\,C + \lambda\,\overline{U}(C)$, where $\overline U(C)$ is the average unmet energy on those days under cap $C$. During the day (stage 2), $C$ is shared equally in real time, so no forecasts are needed. The weight $c/\lambda$ comes from the tariff against \$1 per undelivered kWh.

**Planning the monthly cap.** The same two-stage model works at the monthly level: the operator commits to one cap for the month (stage 1), then schedules each day under it (stage 2). It is solved exactly over 260 weekdays of 2019 and tested on January–February 2020.

# What are the key findings?

We first show what is possible with perfect information, then how close realistic policies get to it.

## With perfect information, scheduling cuts the peak by 58%

![Site power on a typical weekday (79 cars). Bottom: cars plugged in.](../results/figures/final_typical_day.png){width=70%}

With the 6 A minimum-progress guarantee, the oracle lowers the median weekday peak **from 210 to 86 kW: −57.6% (95% CI 56.7–58.0%)**. Equal sharing needs a 166 kW cap to deliver all energy. The optimized schedule needs a lower peak than both equal sharing and uncontrolled charging on 296 of 297 weekdays. The exception is Labor Day 2019, with only 5 cars, when all three peaks are about 12 kW. Equal sharing never needs more than uncontrolled charging.

![Peak power each method needs to deliver every car's energy. Each dot is one weekday; the circle marks the median and the bar spans the middle 50% of days. The dots on the left are quiet days, such as the alternate Fridays off and holidays.](../results/figures/final_peak_distributions.png){width=86%}

## Under real uncertainty

![Median daily peak vs median undelivered energy, 297 weekdays, re-planning every 15 minutes. Lower-left is better.](../results/figures/final_frontier.png){width=70%}

| Policy (re-plan every 15 min unless noted) | Median peak (kW) | Median unmet energy |
|--------------------------------------------------|----------------------|----------------------------|
| Oracle (perfect information) | 86 | 0% |
| Deterministic MPC | 96 | 11.4% |
| Robust MPC, $\Gamma$ = 0.5 / 1 / 1.5 | 115 / 146 / 166 | 3.7 / 1.8 / 1.6% |
| Adaptive MPC, equal / similarity-weighted scenarios | 92 / 92 | 10.6 / 10.5% |
| Adaptive + robust ($\Gamma=0.5$), equal / similarity-weighted | 110 / 110 | 3.3 / 3.3% |
| **Day-ahead two-stage cap + equal sharing** (plan once a day) | **91** | **4.9%** |
| Equal sharing, cap 1.0 / 1.2 / 1.4 × oracle peak (hindsight) | 86 / 104 / 121 | 7.0 / 2.4 / 0.9% |
| Uncontrolled | 214 | 0% |

**How the policies differ.** The table summarizes when each policy decides, what it uses and how it handles what it does not know.

| Policy | Decides | Uses | Deals with uncertainty by |
|---------------------|------------------------|-------------------------|------------------------------|
| Oracle | Once, in hindsight | The whole day, known exactly | Nothing to deal with (benchmark only) |
| Uncontrolled | Never | Nothing | Charging every car at full power on arrival |
| Equal sharing, hindsight cap | Never (cap set after the fact) | That day's optimal peak | Benchmark only: the cap is not knowable in advance |
| Deterministic MPC | Every 15 min or hour | Cars present, stated departures, energy forecasts | Trusting the inputs |
| Robust MPC | Every 15 min or hour | The above, plus each driver's past errors | Planning for earlier departures and more energy ($\Gamma$) |
| Adaptive MPC | Every 15 min or hour | The above, plus the rest of the day on 4 past same weekdays | Leaving room for cars that have not arrived yet |
| Adaptive MPC, similarity-weighted | Every 15 min or hour | The above, plus how closely each past day resembles today so far | Giving more weight to the past days that look like today |
| Adaptive + robust | Every 15 min or hour | Both of the above | Both of the above |
| Day-ahead cap + equal sharing | Once, at 03:00 | Only the 4 past same weekdays | Choosing a cap with a margin, then sharing it without forecasts |

**A naive optimizer fails.** Trusting stated departures and forecast energy, the deterministic MPC leaves 11.4% of energy undelivered. Minimizing the peak means *deferring* charging, and the deferred energy is lost when drivers leave early or need more than forecast.

**Robust optimization repairs it, at a price.** At $\Gamma=0.5$ unmet energy falls to 3.7% for +19 kW of peak; larger $\Gamma$ buys little more. This is the price of robustness.

**Adaptive optimization helps a little on its own and more combined.**

- **Alone:** Anticipating the rest of the day's arrivals lowers the peak by 2.3 kW compared with the deterministic MPC on the same day (lower peak on 67% of days). Unmet energy is about the same (−0.1 points).
- **With robust departures and energy ($\Gamma=0.5$):** It reaches 110 kW and 3.3% unmet, the best real-time optimizer.
- **With similarity weights:** Weighting the 4 days by how much each resembles today changes almost nothing. On the same day, the median difference from equal weights is 0 kW and 0 points. By the time a day shows whether it is busy or quiet, most cars have already arrived (two-thirds by 8 am), so little of the future is left to re-weight.

**Re-planning frequency matters.**

![Re-planning cadence: once a day, hourly (faded), every 15 minutes (solid).](../results/figures/final_cadence.png){width=92%}

Moving from every 15 minutes to hourly costs 5–13 kW of median peak and up to 3 points of unmet energy. Cars arriving mid-hour wait until the next re-plan, and the plan reacts late to early departures. For adaptive + robust, re-planning every 15 minutes delivers more energy on 99% of days.

**The best policy plans ahead instead of micro-managing.** The day-ahead cap, chosen by the two-stage model from the last 4 same weekdays and then shared equally, reaches 91 kW with 4.9% unmet. It even beats equal sharing with caps set in hindsight, which leaves about 5.7% unmet at the same peak.

### The day-ahead cap in depth

**How it works.** Take a Monday as an example.

1. **Look back.** At 03:00, the operator takes the 4 previous Mondays, using only data from before today. For each of those days and each candidate cap $C$ (in 1 kW steps), an LP computes the least energy that would have gone undelivered had the site been limited to $C$ that day.
2. **Choose the cap (stage 1).** The operator picks the $C$ that minimizes the demand cost of the cap plus the expected cost of undelivered energy: $c\,C + \lambda\,\overline U(C)$. A kW of cap costs $c = \$8.83/21 \approx \$0.42$ per weekday and an undelivered kWh costs $\lambda = \$1$, so the cap is raised by 1 kW only while that saves more than 0.42 kWh of expected shortfall. The cap therefore covers most busy days, but not the rare extreme one.
3. **Share it during the day (stage 2).** Every 15 minutes, the cap is split equally among the cars that are plugged in and still need energy. A car limited by its own maximum rate passes its leftover share to the others. A car stops when it is full or leaves.

No driver input or forecast is used during the day. Planning scores each past day under the best possible schedule within the cap, while the day itself runs simple equal sharing. The remaining shortfall comes from this gap and from days when the cap turns out lower than the day needed.

**What it achieves.**

- **Peak:** The median cap is 93 kW (range 76–112 kW) and the median realized peak 91 kW, 57% below uncontrolled charging. Mondays get the highest caps (median 100 kW), Tuesdays and Thursdays the lowest (88 kW).
- **Service:** On the median day, 4.9% of energy is unmet (6.2% over all 297 days combined). 87% of charging sessions end fully charged, and those that do not still receive about 80% of their energy.
- **When the cap binds:** The site reaches the cap on 87% of days. On the other days, mostly the quiet alternate Fridays, nothing is left undelivered.

**Why it works.**

- **It only predicts what is predictable.** How much capacity a day needs can be estimated from recent weeks; who leaves when cannot. Errors average out over the 4 past days.
- **It never defers anyone.** Every car charges from the moment it plugs in, so a driver who leaves early still leaves with something. The deterministic MPC deferred charging and lost 11.4% of the energy.
- **It keeps a small margin.** On 73% of days, the learned cap is above that day's optimal peak (median +6 kW). This buffer helps explain why it beats equal sharing with the hindsight cap, which has no margin.
- **It is not sensitive to how the cap is chosen.** Covering the worst of the 4 past days instead gives almost the same result (91 kW, 4.9%).

**Where it falls short.** Equal sharing ignores deadlines: a car about to leave gets the same share as one staying all afternoon. Giving more of the cap to cars that leave sooner could close part of the remaining 4.9%, but it needs departure information again.

## Planning the monthly cap

With the tariff weight, the two-stage cap is 102 kW, which fully serves 95% of 2019 weekdays. Out of sample (January–February 2020), it leaves 1.0 kWh per day undelivered and falls short on 4.7% of days. Planning for the average day (78 kW) leaves 106 kWh per day undelivered and falls short on 70% of days. Covering the worst day costs 113 kW. The optimal cap is a high quantile of the daily-peak distribution, as in a newsvendor problem.

# Related work

- **Data and system:** ACN-Data [1] and the Adaptive Charging Network [2, 3] introduced the data and an MPC scheduler that is deployed in practice.
- **Online scheduling:** Reference [4] studies online LPs for EV charging.
- **Uncertain departures:** Scenario-based methods handle them [5, 6].
- **Demand charges:** Two-stage stochastic programs for demand charges appear in [7, 8].
- **Our contribution:** We compare deterministic, robust and adaptive formulations, and re-planning cadences, in **one causal simulation on 297 real days**, with forecasts calibrated only on past data. We show that the gains under uncertainty come mostly from planning the cap from history.

# What is the impact?

For someone running a workplace charging site, our results give four practical lessons.

First, an operator should not deploy a peak-minimizing optimizer that simply trusts what drivers enter in the app. To keep the peak low, it delays charging, so any driver who leaves early drives off without the energy they needed. In our simulation, it left about 11% of the energy undelivered.

Second, and this is our main recommendation, the operator should use the day-ahead cap with equal sharing: learn each day's power cap from the same weekday over the past four weeks, then share that cap equally among the cars plugged in. This is simple to run: it needs one number per day and no driver inputs during the day. It kept the median peak at 91 kW, 57% below uncontrolled charging, while delivering all but 4.9% of the energy on the median day. 87% of charging sessions ended fully charged, and those that did not still received about 80% of their energy. An operator who wants fewer shortfalls can simply raise the cap a little.

Third, an operator who wants to control each car in real time should add robust protection against early departures and re-plan every 15 minutes. This combination reached 110 kW with 3.3% of the energy undelivered.

Finally, the same two-stage idea can size the monthly power contract. Planning for an average day (78\ kW) falls short on 70% of days, while the two-stage cap of 102 kW falls short on fewer than 5% of days.

# Limitations

Our results have three main limitations. First, the energy target is what each car actually took, which may be less than its driver wanted, because it is capped by the length of the stay, the car and ACN's own scheduler. Second, the minimum-rate constraint is a progress guarantee rather than a per-slot hardware minimum: a car that is ahead of the pace may briefly charge below 6 A. Third, the study covers a single site (JPL), on weekdays only, before COVID, so the results may not carry over to other sites or to post-pandemic commuting patterns.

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

**Reproducibility.** github.com/Raymode001/ev_charging_opti (branch `full-project-with-raw-data`). `python -m acn.run_final` reproduces Section 4.2 (`--set knn` adds the similarity-weighted rows); `notebooks/main_results.ipynb` builds every figure; `python -m pytest` runs the tests.
