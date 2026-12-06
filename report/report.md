---
title: "Charging Under Uncertainty: Peak-Minimizing EV Scheduling at a Workplace Site"
subtitle: "15.C57 Optimization — Term Project Technical Report"
author: "Alex Groiser, Janhavi Deshpande, Raymond Gong `\\\\ \\small`{=latex} [Video](https://drive.google.com/file/d/1GFV5wNdfHTkJFgKARtqXD4W0IqLDrW2h/view?usp=share_link) · [Interactive artifact](https://claude.ai/artifact/7YCdTyUDZhvHvGg3ETaZbH?sk=Bh8qPld5FRSxOt9cC9CQvQ#nominal)"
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

# Core problem
We study how to schedule electric vehicle charging at a workplace charging site so that the site's **peak electricity demand** is minimized, while every driver still leaves with the energy they need. This is a “flattening the curve” problem, similar to the hospital capacity problem during Covid. The goal is a flatter load, not less energy: the same energy spread over more hours puts less stress on the grid connection at any one time. The peak also matters for cost: utilities charge commercial sites a monthly demand charge, a fee per kW of the highest power the site draws that month. For instance, if every car charges at full power the moment it plugs in, the morning rush hour creates a sharp spike, although most cars stay parked 7–9 hours and need only a fraction of that time to charge.

The schedule decides how fast each car charges in every 15-minute slot, based on how much energy it needs, its maximum charging rate and how long it stays plugged in. Using real charging sessions, we measure how much such a schedule improves on charging that starts as soon as a car plugs in.

We ask: **How far can scheduling lower the daily peak while ensuring each driver receives their specific energy demand? How much of that reduction remains when the operator does not know the future?** In practice:

- Cars arrive unannounced.
- Drivers leave earlier or later than stated on the scheduling app.
- Drivers ask for more energy than they end up taking.

We judge each policy on two numbers: its peak in kW and the share of drivers' energy it fails to deliver. To handle the uncertainty, we use robust and adaptive optimization, and a two-stage model that sets one power cap per day.

**Main recommendations.** Based on 297 weekdays of real data:

- **Do not trust driver inputs:** An optimizer that minimizes the peak using the stated departure times delays charging, so drivers who leave early go without energy. It left about 11% of the energy undelivered.
- **Use a day-ahead cap with equal sharing:** Each morning, choose the day's power cap from the same weekday over the past four weeks, then split it equally among the cars charging. This kept the median peak at 91 kW, 57% below uncontrolled charging, with 4.9% of the energy undelivered on the median day.
- **For real-time control, add robustness and re-plan every 15 minutes:** This combination reached 110 kW with 3.3% of the energy undelivered.
- **Size the monthly cap with the two-stage model:** A cap planned for an average day falls short on 70% of days; the two-stage cap falls short on fewer than 5%.

# Data

**ACN-Data** [1]: Real sessions from Caltech's Adaptive Charging Network: 68,745 sessions across three sites (the Caltech campus, the JPL garage and an office building), downloaded through the ACN API. We run the optimization on the Jet Propulsion Laboratory (JPL) garage (33,638 recorded sessions).

- **Main site:** The JPL garage on weekdays from January 2019 to February 2020: 297 days, with about 65 cars per weekday sharing 52 chargers.
- **Each session:** The plug-in and unplug times, the energy delivered and the driver ID. App users (97%) also enter, at plug-in, when they plan to leave and how much energy they want. Drivers can edit these entries later; we use the first entry, made at plug-in.

**The data has inherent randomness.** Drivers do not behave as they say they will. We measured three sources of uncertainty on these 297 days:

- **Departures:** 39% of stated departure times are off by more than 2 hours, and 35% of drivers leave *earlier* than they said.
- **Energy:** Drivers take a median of 0.62 of the energy they first request.
- **Arrivals:** The variance of daily arrivals is 5.4 times their mean, while a Poisson process would have a variance equal to its mean. The reason is that the data contains both busy days and quiet alternate Fridays (many JPL staff have every other Friday off). Across days, the number of arrivals before 9 am and the number after 9 am have a correlation of 0.59, so a quiet morning predicts a quiet afternoon.

Each car's maximum charging rate is estimated from its driver's history. Rates are bimodal (about 3.3 and 6 kW, set by the car's on-board charger), both below the charger's limit of 6.656 kW per car (32 A at 208 V).

We cleaned the data (time zones, ID formats, likely recording errors); Appendix A gives the details.

# Methodology

We first find the best possible schedule when the whole day is known in advance (perfect foresight). No operator can achieve it, but it gives the lowest possible peak, against which every realistic policy is compared. We then add uncertainty. Robust optimization protects the plan against wrong driver inputs. Adaptive (two-stage) optimization splits decisions into a stage 1 made now and a stage 2 made once more is known.

## Core model

The model decides how much power each car receives in every 15-minute slot of the day. Days run from 03:00 to 03:00 in 15-minute slots ($\Delta t = 0.25$ h). The decision $r_{it}$ is car $i$'s average power in slot $t$; $a_{it}\in[0,1]$ is the fraction of the slot it is plugged in; $p_i$ is its maximum rate; $E_i$ its energy need. $P$ is the site's peak, the largest total power over all slots, and $s$ runs over the slots up to $t$.

$$
\begin{aligned}
\min_{r,P}\quad & P \\
\text{s.t.}\quad & \sum_i r_{it} \le P && \forall t \\
& \sum_t r_{it}\,\Delta t = E_i && \forall i \\
& 0 \le r_{it} \le a_{it}\,p_i && \forall i,t \\
& \sum_{s\le t} r_{is}\,\Delta t \ \ge\ \min\Big(E_i,\ r_{\min}\sum_{s\le t}a_{is}\,\Delta t\Big) && \forall i,t \qquad (r_{\min}=6\text{ A}=1.25\text{ kW})
\end{aligned}
$$

Chargers are controlled in amps, and a real charger cannot run below 6 A: it is either off or at 6 A or more. Writing that rule exactly needs binary variables, which turns the LP into a mixed-integer program (MIP). The last constraint is a minimum-progress guarantee, our LP approximation of that minimum rate. By any moment, each car must have received at least the energy it would have got by charging at 6 A (1.25 kW at 208 V) since it plugged in, or its full need if that is smaller. We call this the 6 A pace. Without it, 45% of cars fall behind the 6 A pace in the optimal schedule. 

**Benchmarks.** We compare against two simple rules that need no optimization:

- **Uncontrolled:** Every car charges at full power from the moment it plugs in.
- **Equal sharing:** The site has a power cap, split equally among the cars still charging.

| Modelling choice | Alternative | Why |
|---|---|---|
| Energy target = delivered kWh (what the car took) | Requested kWh | Requests are inflated (×1.6, the inverse of 0.62) and often exceed what the stay allows |
| Fractional slot availability $a_{it}$ | Rounding times to slots | Rounding made 4.3% of sessions infeasible |
| Per-car rate from data | 6.656 kW for all | Real cars are slower; uniform rates inflate the uncontrolled peak by ~45 kW |
| LP with minimum progress | MIP with an "off or at least 6 A" rule | Same service guarantee for early leavers; stays an LP (~0.01 s per day). Per-slot hardware minimum not enforced |

## Simulation

The LP above knows every arrival, departure and energy need in advance, so it is an oracle: the best any schedule could do. No operator has this information. Our simulation of reality works as follows:

- **At each re-plan, the controller knows only:** The cars that have arrived, each driver's first stated departure, a forecast of their energy need (0.62 × request, or the historical mean without the app) and an estimate of each car's charging rate from that driver's past sessions.
- **Calibration:** All forecasts and per-driver statistics, including charging rates and the past days used for the day-ahead cap, use only sessions that ended before that day.
- **Reality:** Cars leave at their actual time, draw at most their *true* charging rate (estimated from all of the driver's sessions) and take at most their true need. Unmet energy is what a car lacked when it left.

We compare four families of policies. The first three re-plan during the day, every 15 minutes or every hour; the day-ahead cap (below) plans once a day.

**Deterministic MPC** (model predictive control). At each re-plan, the controller re-solves the LP for the cars present, trusting their stated departures and forecast energy. It applies the plan until the next re-plan, a period we call a block (15 minutes or 1 hour), and then repeats. It implicitly assumes no more cars will arrive.

**Robust MPC.** Instead of trusting each driver's inputs, the controller protects against them being wrong. Each car's departure and energy lie in an uncertainty set built from that driver's history:
$$
\begin{aligned}
d_i &\ \ge\ \text{stated}_i + \mu_i - \Gamma\sigma_i \\
E_i &\ \le\ E^f_i + \min(\Gamma,1)\,(E^{\text{req}}_i - E^f_i)
\end{aligned}
$$
where:

- $\text{stated}_i$ is the departure time the driver entered, and $d_i$ is the departure time the plan must finish charging by.
- $\mu_i,\sigma_i$ are the mean and standard deviation of the driver's past departure errors (a positive error means leaving later than stated).
- $E^f_i$ is the energy forecast (0.62 × request), and $E^{\text{req}}_i$ is the energy requested.
- $\Gamma$ is the number of standard deviations of protection. A larger $\Gamma$ assumes an earlier departure and more energy, up to the full request at $\Gamma = 1$.

Each constraint involves one car only, so the robust plan uses the worst case in the set: the earliest departure and the largest energy. We test $\Gamma$ = 0.5, 1 and 1.5. In the data, the actual departure is no earlier than the assumed one for 74%, 87% and 93% of sessions, respectively.

Drivers with too little history get site-level statistics instead, which gives newcomers a wider margin (Appendix B).

**Adaptive MPC.** A two-stage stochastic program, re-solved at each re-plan, that leaves room for cars that have not arrived yet. Scenario $k = 1,\dots,K$ ($K = 4$) is the rest of today as it actually happened on the $k$-th most recent same weekday, with probability $\pi_k$. The plan fixes the rates of the cars present for the current block (stage 1) and, for each scenario, plans the rest of the day for those cars and for the scenario's later arrivals (stage 2). Only stage 1 is applied. Appendix C gives the full formulation.
The scenarios take the rest of the day's demand directly from past data. The data rejects a memoryless (Poisson) arrival model, in which the number of arrivals so far says nothing about the arrivals still to come, so we use whole historical days, which keep the time-of-day profile and the busy/quiet-day mix. 

**Similarity-weighted scenarios.** The 4 past weekdays do not have to be equally likely. A quiet morning predicts a quiet afternoon, so this variant keeps the same 4 days but re-weights them at every re-plan (the $\pi_k$ above) by how closely each one resembled today so far:

- **Similarity:** It compares the cars that have arrived, the energy they requested and the stays they stated, which are all known at plug-in.
- **Weights:** A day that looks more like today counts more. Each of the three quantities is divided by its spread across the 4 days, the distance to today is computed from these scaled values, and each day's weight is a Gaussian function of its distance. The weights are normalized to probabilities. Before the first car arrives, the 4 days are equally likely.

**Re-planning cadence.** How often should the operator re-optimize?

- **Every 15 minutes:** The plan reacts within 15 minutes to every arrival or departure.
- **Hourly:** The plan is fixed for the hour, and cars arriving mid-hour are included in the next re-plan.
- **Day-ahead (once a day):** The operator chooses one site power cap at 03:00 and does not re-plan during the day (see below).

**Day-ahead cap.** At 03:00, before any car arrives, the operator commits to one site power cap $C$ for the day (stage 1). The cap is chosen from the $K = 4$ most recent same weekdays, indexed $k = 1,\dots,K$, using only data from before today:

$$
\min_{C \ge 0}\quad c\,C \;+\; \lambda\,\frac{1}{K}\sum_{k=1}^{K} U_k(C)
$$

where $U_k(C)$ is the least energy that would have gone undelivered on past day $k$ if the site had been limited to $C$:

$$
\begin{aligned}
U_k(C) = \min_{r,u}\quad & \sum_i u_i \\
\text{s.t.}\quad & \sum_i r_{it} \le C && \forall t \\
& \sum_t r_{it}\,\Delta t + u_i = E_i && \forall i \\
& 0 \le r_{it} \le a_{it}\,p_i && \forall i,t \\
& u_i \ge 0 && \forall i
\end{aligned}
$$

- $C$ is the site power cap in kW, the only stage-1 decision.
- $c$ is the demand charge for 1 kW of cap for one weekday: \$8.83 per kW per month [OpenEI], spread over 21 weekdays, or about \$0.42.
- $\lambda$ is the cost of one undelivered kWh, set to \$1. Energy a driver does not receive has no market price, so this is a chosen value, several times the price of a kWh of electricity. The choice matters little: for the monthly cap below, raising $\lambda$ from \$0.30 to \$10 raises the cap only from 95 to 109 kW.
- $u_i$ is the energy car $i$ would not have received. The cars $i$ are those of past day $k$, and $r_{it}$, $a_{it}$, $p_i$, $E_i$ and $\Delta t$ are as in the core model. $E_i$ is what the car actually took, and $p_i$ is estimated only from sessions before that day. The 6 A pace is not imposed here.

Because $C$ is the only stage-1 decision, we solve $U_k(C)$ for every cap in 1 kW steps and pick the cap with the lowest total cost, which gives the exact optimum.

During the day (stage 2), every 15 minutes, the cap is split equally among the cars that are plugged in and still need energy. No optimization is solved and no forecast is used during the day.

The planning model and the day itself differ on purpose. When choosing $C$, each past day is scored with the best possible schedule under the cap ($U_k(C)$), but the real day uses equal sharing, which can leave more energy undelivered under the same cap. We accept this gap because equal sharing needs no driver inputs or forecasts during the day.

**Planning the monthly cap.** The same model sets one cap for a whole month. The past days are the 260 weekdays of 2019 ($K = 260$), and the cap is tested on January–February 2020. We compare it with two simple rules that also use the 2019 days:

- **Average-day plan:** The cap equals the average of the 2019 days' optimal peaks, the cap that is right for an average day.
- **Worst-day plan:** The cap equals the largest of those peaks, so that every 2019 day is fully served.

# Key findings

We first show what is possible with perfect information, then how close realistic policies get to it.

## Perfect information

![Site power on a typical weekday (79 cars). Bottom: cars plugged in.](../results/figures/final_typical_day.png){width=60%}

With the 6 A minimum-progress guarantee, the oracle lowers the median weekday peak **from 210 to 86 kW: −57.6% (95% CI 56.7–58.0%)**. The confidence interval comes from resampling the 297 days with replacement (bootstrap). Equal sharing needs a 166 kW cap to deliver all energy. The optimized schedule needs a lower peak than both equal sharing and uncontrolled charging on 296 of 297 weekdays. The exception is Labor Day 2019, with only 5 cars, when all three peaks are about 12 kW. Equal sharing never needs more than uncontrolled charging.

![Peak power each method needs to deliver every car's energy. Each dot is one weekday; the circle marks the median and the bar spans the middle 50% of days. The dots on the left are quiet days, such as the alternate Fridays off and holidays.](../results/figures/final_peak_distributions.png){width=74%}

## Under uncertainty

![Median daily peak vs median undelivered energy, 297 weekdays, re-planning every 15 minutes. Lower-left is better.](../results/figures/final_frontier.png){width=60%}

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

Appendix D summarizes when each policy decides, what it uses and how it handles what it does not know.

**A naive optimizer fails.** Trusting stated departures and forecast energy, the deterministic MPC leaves 11.4% of energy undelivered. Minimizing the peak means *deferring* charging, and the deferred energy is lost when drivers leave early or need more than forecast.

**Robust optimization repairs it, at a price.** At $\Gamma=0.5$ unmet energy falls to 3.7% for +19 kW of peak. Larger $\Gamma$ lowers unmet energy by only about 2 more percentage points, for 31–51 kW more peak. This extra peak is the price of robustness: the cost of protecting the plan against wrong inputs.

**Adaptive optimization helps a little on its own and more combined.**

- **Alone:** Anticipating the rest of the day's arrivals lowers the peak by 2.3 kW compared with the deterministic MPC on the same day (lower peak on 67% of days). Unmet energy is about the same (−0.1 percentage points).
- **With robust departures and energy ($\Gamma=0.5$):** It reaches 110 kW and 3.3% unmet, the best real-time optimizer.
- **With similarity weights:** Weighting the 4 days by how much each resembles today changes almost nothing. On the same day, the median difference from equal weights is 0 kW and 0 percentage points. By the time a day shows whether it is busy or quiet, most cars have already arrived (two-thirds by 8 am), so little of the future is left to re-weight.

**Re-planning frequency matters.**

![Re-planning cadence: once a day, hourly (faded), every 15 minutes (solid).](../results/figures/final_cadence.png){width=80%}

Moving from every 15 minutes to hourly costs 5–13 kW of median peak and up to 3 percentage points of unmet energy. Cars arriving mid-hour wait until the next re-plan, and the plan reacts late to early departures. For adaptive + robust, re-planning every 15 minutes delivers more energy on 99% of days.

**The best policy plans ahead instead of micro-managing.** The day-ahead cap, chosen by the two-stage model from the last 4 same weekdays and then shared equally, reaches 91 kW with 4.9% unmet. It even beats equal sharing with caps set in hindsight, which leaves about 5.7% unmet at the same peak.

### Day-ahead cap

**How it works.** Take a Monday as an example.

1. **Look back.** At 03:00, the operator takes the 4 previous Mondays, using only data from before today. For each of those days and each candidate cap $C$ (in 1 kW steps), the LP $U_k(C)$ above computes the least energy that would have gone undelivered had the site been limited to $C$ that day.
2. **Choose the cap (stage 1).** The operator picks the $C$ with the lowest demand cost plus average cost of undelivered energy. A kW of cap costs about \$0.42 per weekday and an undelivered kWh costs \$1, so the cap is raised by 1 kW only while that saves more than 0.42 kWh of average shortfall. The cap therefore covers most busy days, but not the rare extreme one.
3. **Share it during the day (stage 2).** Every 15 minutes, the cap is split equally among the cars that are plugged in and still need energy. A car limited by its own maximum rate passes its leftover share to the others. A car stops when it is full or leaves.

No driver input or forecast is used during the day. The cap is chosen assuming the best possible schedule under it, but the day uses equal sharing (see the methodology). The remaining shortfall comes from this gap and from days when the cap is lower than the day needed.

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

## Monthly cap

With $c \approx \$0.42$ and $\lambda = \$1$, the two-stage cap is 102 kW, which fully serves 95% of 2019 weekdays. Out of sample (January–February 2020, days not used to choose the cap), it leaves 1.0 kWh per day undelivered and falls short on 4.7% of days. The average-day plan (78 kW) leaves 106 kWh per day undelivered and falls short on 70% of days. The worst-day plan needs 113 kW. The optimal cap is a high quantile of the daily-peak distribution, as in a newsvendor problem, where the order size weighs the cost of ordering too much against the cost of running short.

# Related work

- **Data and system:** ACN-Data [1] and the Adaptive Charging Network [2, 3] introduced the data and an MPC scheduler that is deployed in practice.
- **Online scheduling:** Reference [4] studies online LPs for EV charging.
- **Uncertain departures:** Scenario-based methods handle them [5, 6].
- **Demand charges:** Two-stage stochastic programs for demand charges appear in [7, 8].
- **Our contribution:** We compare deterministic, robust and adaptive formulations, and re-planning cadences, in **one causal simulation on 297 real days** (each decision uses only information available at that moment), with forecasts calibrated only on past data. We show that the gains under uncertainty come mostly from planning the cap from history.

# Impact

For an operator, the four recommendations in Section 1 come down to this. The day-ahead cap is the easiest to deploy: one number per day, computed overnight from four past weekdays, with no driver input or forecast during the day, and a single knob (raise the cap) for fewer shortfalls. It cuts the median daily peak from 214 kW uncontrolled to 91 kW, which lowers the demand charge and leaves room on the same grid connection for more chargers. A real-time optimizer is worth running only with robust protection and 15-minute re-planning: one that trusts app inputs leaves 11% of the energy undelivered, while uncontrolled charging delivers all of it. Finally, the same two-stage model sizes the monthly contract at 102 kW, where a plan for the average day falls short on 70% of days.

# Limitations

Our results have three main limitations. First, we do not know how much energy drivers really needed, only how much their car took. That amount was limited by the length of the stay, by the car, and by the scheduler that already ran at the garage when the data was recorded. If true needs were higher, every policy would need a higher peak or leave more energy undelivered than we report. Second, a real charger is either off or at 6 A or more. Our LP only requires each car to stay on the 6 A pace since it plugged in, so a car that is ahead of the pace may briefly charge below 6 A. Enforcing the exact rule needs binary variables (a MIP). Third, the study covers a single site (JPL), on weekdays only, before COVID, so the results may not carry over to other sites or to post-pandemic commuting patterns.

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

\newpage

# Appendix A: Data cleaning {-}

Data cleaning was required. Times were converted from UTC to Pacific time, accounting for daylight-saving changes, so that every day starts at 03:00 local time. Site and cluster IDs (a cluster is a group of chargers within a site) were zero-padded, because some Caltech rows stored them without leading zeros, so that ID formats match across the ACN datasets. We flagged likely data errors: duplicate session IDs, plugging in for zero or negative time, two sessions on the same charger at the same plug-in time, and more energy than physically possible at 7 kW (the charger limit, rounded up) for the time plugged in.

We engineered these columns: arrival_hour (when the car arrived), dwell_h (total time plugged in), charging_h (time until charging finished), idle_h (time plugged in after charging finished), avg_kw_dwell (energy delivered divided by the total time plugged in), local_date (the local date of arrival), app_user (whether the driver entered a request in the app), and departure_error (actual departure minus stated departure).

# Appendix B: Drivers with little history {-}

The uncertainty set is personal only when the driver has enough history. Otherwise, the controller falls back on what it knows about the site as a whole. All of these statistics come from sessions that ended before the day being planned.

- **Departures:** A driver needs at least 5 past sessions with a stated departure to get their own $\mu_i, \sigma_i$. New or occasional drivers get the errors of all past drivers at the site instead: a mean of about +0.9 h (leaving later than stated) and a standard deviation of about 3.0 h, wider than the typical regular driver's 2.3 h. Newcomers therefore get a wider safety margin.
- **No stated departure:** A driver who does not use the app gets an estimated departure of their arrival time plus the median stay of cars that arrived in the same hour, with the site-level error around it.
- **Energy:** This set is not personalized for anyone. App users are forecast to take 0.62 of their request, with the full request as the worst case. Drivers without the app get the site's mean delivered energy, with its 95th percentile as the worst case.
- **Charging rate:** A driver with at least 3 past sessions gets their own rate estimate; everyone else gets the site median.

$\Gamma$ is the same for everyone; only the center and width of each driver's set change. On the 297 test days, 92% of sessions came from drivers with their own departure history, 97% included a stated departure and 94% had their own rate estimate.

# Appendix C: Adaptive MPC formulation {-}

At a re-plan, $B$ is the set of slots in the current block and $L$ the set of later slots of the day; scenario $k$ has probability $\pi_k$.

$$
\begin{aligned}
\min\quad & \sum_{k=1}^{K} \pi_k \Big( P_k + M \big(\textstyle\sum_i u_{ik} + \sum_{j \in J_k} v_{jk}\big) \Big) \\
\text{s.t.}\quad & \sum_i x_{it} \le P_k && \forall k,\ t \in B \\
& \sum_i y_{itk} + \sum_{j \in J_k} z_{jtk} \le P_k && \forall k,\ t \in L \\
& P_k \ge \hat P && \forall k \\
& \sum_{t \in B} x_{it}\,\Delta t + \sum_{t \in L} y_{itk}\,\Delta t + u_{ik} = R_i && \forall i,k \\
& \sum_{t \in L} z_{jtk}\,\Delta t + v_{jk} = E_{jk} && \forall k,\ j \in J_k \\
& 0 \le x_{it} \le a_{it}\,p_i,\quad 0 \le y_{itk} \le a_{it}\,p_i,\quad 0 \le z_{jtk} \le a_{jtk}\,p_{jk} \\
& u_{ik} \ge 0,\quad v_{jk} \ge 0
\end{aligned}
$$

- **Here-and-now (stage 1):** $x_{it}$ is the rate of present car $i$ in block slot $t$. It is the same in every scenario, and it is the only part of the plan that is applied. It also respects the 6 A pace.
- **Wait-and-see (stage 2):** $y_{itk}$ is the rate of present car $i$ in later slot $t$ under scenario $k$. $J_k$ is the set of cars that arrived after this time on past day $k$, and $z_{jtk}$ is their rate. They can start charging only after the block, as they would in reality.
- **Present cars:** $R_i$ is the energy car $i$ still needs according to the plan: the forecast (or the robust value) minus what it has already received. $a_{it}$ uses the planned departure: the stated one, or $d_i$ in the robust version.
- **Scenario cars:** $E_{jk}$, $p_{jk}$ and $a_{jtk}$ are the energy, estimated rate and availability of car $j$ on past day $k$.
- **Peaks:** $P_k$ is the site's peak under scenario $k$. $\hat P$ is the peak already reached today, which the plan cannot lower.
- **Unmet energy:** $u_{ik}$ and $v_{jk}$ are the energy a present car or a scenario car would not receive. Each kWh costs $M = 1000$, against 1 per kW of peak, so the plan leaves energy unmet only when it cannot deliver it.
- **Probabilities:** $\pi_k = 1/K$, or the similarity weights below.

The code also adds a very small cost that grows with time, so that, between two otherwise equal plans, the one that charges earlier is chosen.

# Appendix D: How the policies differ {-}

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

# Appendix E: AI use and reproducibility {-}

**AI use.** We used an AI assistant (Claude, Anthropic) for:

- Data download and cleaning code.
- Partial implementation and testing of the optimization models from our formulations.
- Figures, slide formatting and the interactive artifact.
- Literature search.
- Revising the report and the video script.

The team made all modelling decisions and verified the results.

**Reproducibility.** github.com/Raymode001/ev_charging_opti (branch `full-project-with-raw-data`). `python -m acn.run_final` reproduces Section 4.2 (`--set knn` adds the similarity-weighted rows); `notebooks/main_results.ipynb` builds every figure; `python -m pytest` runs the tests.
